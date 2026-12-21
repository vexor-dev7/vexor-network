"""Manual procurement, delivery and supplier records (owner/operator)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_session
from app.db.enums import AdminRole, OrderStatus
from app.db.models import Administrator, Order, Supplier, SupplierPurchase
from app.services import fulfillment as fsvc
from app.services.audit import log_action
from app.services.orders import InvalidState
from app.web.deps import flash, render, require_role, verify_csrf

router = APIRouter()
ops = require_role(AdminRole.OWNER, AdminRole.OPERATOR)
_DELIVERABLE = (OrderStatus.CONFIG_PURCHASED, OrderStatus.CONFIG_DELIVERED, OrderStatus.COMPLETED)


def _back(public_id: str) -> RedirectResponse:
    return RedirectResponse(f"/orders/{public_id}", status_code=303)


def _parse_date(value: str) -> datetime | None:
    value = value.strip()
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


@router.post("/orders/{public_id}/procure", dependencies=[Depends(verify_csrf)])
async def procure(public_id: str, request: Request, supplier_name: str = Form(...),
                  supplier_reference: str = Form(""), cost_toman: int = Form(...),
                  purchased_on: str = Form(""), config_text: str = Form(...),
                  instructions: str = Form(""), qr_file: UploadFile | None = File(None),
                  admin: Administrator = Depends(ops),
                  session: AsyncSession = Depends(get_session)):
    order = (await session.execute(select(Order).where(Order.public_id == public_id))
             ).scalar_one_or_none()
    if order is None:
        flash(request, "سفارش پیدا نشد.", "err")
        return RedirectResponse("/orders", status_code=303)
    purchased_at = _parse_date(purchased_on) or datetime.now(timezone.utc)
    if purchased_on.strip() and _parse_date(purchased_on) is None:
        flash(request, "تاریخ خرید معتبر نیست.", "err")
        return _back(public_id)
    if not supplier_name.strip() or not config_text.strip() or len(config_text) > 20000:
        flash(request, "نام تأمین‌کننده و متن کانفیگ الزامی است.", "err")
        return _back(public_id)
    if not 0 <= cost_toman <= 1_000_000_000:
        flash(request, "هزینه خرید معتبر نیست.", "err")
        return _back(public_id)
    qr_bytes = None
    if qr_file is not None and qr_file.filename:
        qr_bytes = await qr_file.read(fsvc.MAX_QR_BYTES + 1)
        if len(qr_bytes) > fsvc.MAX_QR_BYTES or not fsvc.is_supported_image(qr_bytes):
            flash(request, "تصویر QR باید PNG یا JPEG و کمتر از ۲ مگابایت باشد.", "err")
            return _back(public_id)
    try:
        config = await fsvc.record_procurement(
            session, order, supplier_name=supplier_name, supplier_reference=supplier_reference,
            cost_toman=cost_toman, purchased_at=purchased_at, config_text=config_text,
            instructions=instructions, qr_bytes=qr_bytes, admin_id=admin.id)
    except InvalidState:
        flash(request, "این سفارش در وضعیت «در انتظار تهیه کانفیگ» نیست.", "err")
        return _back(public_id)
    await fsvc.enqueue_delivery(session, order, config)
    flash(request, "تهیه ثبت شد و کانفیگ در صف ارسال به مشتری قرار گرفت.")
    return _back(public_id)


@router.post("/orders/{public_id}/deliver", dependencies=[Depends(verify_csrf)])
async def deliver(public_id: str, request: Request, admin: Administrator = Depends(ops),
                  session: AsyncSession = Depends(get_session)):
    """Send (or re-send) the stored config to the order's own customer."""
    order = (await session.execute(select(Order).where(Order.public_id == public_id))
             ).scalar_one_or_none()
    config = await fsvc.get_latest_config(session, order.id) if order else None
    if order is None or config is None or order.status not in _DELIVERABLE:
        flash(request, "برای این سفارش کانفیگی برای ارسال وجود ندارد.", "err")
        return _back(public_id)
    log_action(session, admin.id, "config_delivery_queued", public_id)
    queued = await fsvc.enqueue_delivery(session, order, config)
    flash(request, "در صف ارسال قرار گرفت." if queued
          else "این درخواست همین الان ثبت شده است؛ چند لحظه صبر کنید.")
    return _back(public_id)


@router.post("/orders/{public_id}/manual-info", dependencies=[Depends(verify_csrf)])
async def manual_info(public_id: str, request: Request, expiration: str = Form(""),
                      traffic: str = Form(""), sub_status: str = Form(""),
                      admin: Administrator = Depends(ops),
                      session: AsyncSession = Depends(get_session)):
    order = (await session.execute(select(Order).where(Order.public_id == public_id))
             ).scalar_one_or_none()
    if order is None:
        return RedirectResponse("/orders", status_code=303)
    fsvc.set_manual_info(order, _parse_date(expiration), traffic, sub_status)
    log_action(session, admin.id, "manual_info_updated", public_id)
    await session.commit()
    flash(request, "اطلاعات دستی ذخیره شد.")
    return _back(public_id)


@router.get("/suppliers")
async def suppliers(request: Request, admin: Administrator = Depends(ops),
                    session: AsyncSession = Depends(get_session)):
    items = (await session.execute(select(Supplier).order_by(Supplier.name))).scalars().all()
    totals = {sid: (n, total) for sid, n, total in (await session.execute(
        select(SupplierPurchase.supplier_id, func.count(SupplierPurchase.id),
               func.coalesce(func.sum(SupplierPurchase.cost_toman), 0))
        .group_by(SupplierPurchase.supplier_id))).all()}
    purchases = (await session.execute(
        select(SupplierPurchase, Supplier.name, Order.public_id)
        .outerjoin(Supplier, SupplierPurchase.supplier_id == Supplier.id)
        .outerjoin(Order, SupplierPurchase.order_id == Order.id)
        .order_by(SupplierPurchase.purchased_at.desc()).limit(50))).all()
    return render(request, "suppliers.html", admin, items=items, totals=totals,
                  purchases=purchases)


@router.post("/suppliers", dependencies=[Depends(verify_csrf)])
async def add_supplier(request: Request, name: str = Form(...), contact: str = Form(""),
                       notes: str = Form(""), admin: Administrator = Depends(ops),
                       session: AsyncSession = Depends(get_session)):
    if not name.strip():
        flash(request, "نام تأمین‌کننده الزامی است.", "err")
    else:
        session.add(Supplier(name=name.strip(), contact=contact.strip() or None,
                             notes=notes.strip() or None))
        log_action(session, admin.id, "supplier_created", detail=name.strip())
        await session.commit()
        flash(request, "تأمین‌کننده اضافه شد.")
    return RedirectResponse("/suppliers", status_code=303)


@router.post("/suppliers/{sid}/update", dependencies=[Depends(verify_csrf)])
async def update_supplier(sid: int, request: Request, name: str = Form(...),
                          contact: str = Form(""), notes: str = Form(""),
                          admin: Administrator = Depends(ops),
                          session: AsyncSession = Depends(get_session)):
    supplier = await session.get(Supplier, sid)
    if supplier and name.strip():
        supplier.name, supplier.contact = name.strip(), contact.strip() or None
        supplier.notes = notes.strip() or None
        log_action(session, admin.id, "supplier_updated", f"supplier:{sid}")
        await session.commit()
        flash(request, "ذخیره شد.")
    return RedirectResponse("/suppliers", status_code=303)
