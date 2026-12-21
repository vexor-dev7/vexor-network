"""Packages and bank cards (owner only). Every change is written to the audit log."""
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.text import parse_card_number
from app.db.base import get_session
from app.db.enums import AdminRole
from app.db.models import Administrator, Order, Package, Payment, PaymentCard
from app.services.audit import log_action
from app.web.deps import flash, render, require_role, verify_csrf

router = APIRouter()
owner_only = require_role(AdminRole.OWNER)


def _package_error(volume_gb: int, price_toman: int) -> str | None:
    if not 1 <= volume_gb <= 10000:
        return "حجم باید بین ۱ تا ۱۰۰۰۰ گیگابایت باشد."
    if not 0 <= price_toman <= 1_000_000_000:
        return "قیمت (تومان) معتبر نیست."
    return None


@router.get("/packages")
async def packages(request: Request, admin: Administrator = Depends(owner_only),
                   session: AsyncSession = Depends(get_session)):
    items = (await session.execute(select(Package).order_by(Package.sort_order,
                                                            Package.volume_gb))).scalars().all()
    return render(request, "packages.html", admin, items=items)


@router.post("/packages", dependencies=[Depends(verify_csrf)])
async def add_package(request: Request, volume_gb: int = Form(...), price_toman: int = Form(...),
                      description: str = Form(""), sort_order: int = Form(0),
                      is_active: str = Form(""), admin: Administrator = Depends(owner_only),
                      session: AsyncSession = Depends(get_session)):
    if (err := _package_error(volume_gb, price_toman)):
        flash(request, err, "err")
    else:
        pkg = Package(volume_gb=volume_gb, price_toman=price_toman, sort_order=sort_order,
                      description=description.strip() or None, is_active=bool(is_active))
        session.add(pkg)
        await session.flush()
        log_action(session, admin.id, "package_created", f"package:{pkg.id}",
                   f"{volume_gb}GB / {price_toman} toman")
        await session.commit()
        flash(request, "پکیج اضافه شد.")
    return RedirectResponse("/packages", status_code=303)


@router.post("/packages/{pid}/update", dependencies=[Depends(verify_csrf)])
async def update_package(pid: int, request: Request, volume_gb: int = Form(...),
                         price_toman: int = Form(...), description: str = Form(""),
                         sort_order: int = Form(0), admin: Administrator = Depends(owner_only),
                         session: AsyncSession = Depends(get_session)):
    pkg = await session.get(Package, pid)
    if pkg and (err := _package_error(volume_gb, price_toman)):
        flash(request, err, "err")
    elif pkg:
        log_action(session, admin.id, "package_updated", f"package:{pid}",
                   f"{pkg.volume_gb}GB/{pkg.price_toman} -> {volume_gb}GB/{price_toman}")
        pkg.volume_gb, pkg.price_toman, pkg.sort_order = volume_gb, price_toman, sort_order
        pkg.description = description.strip() or None
        await session.commit()
        flash(request, "پکیج ذخیره شد. سفارش‌های قبلی با قیمت زمان ثبت باقی می‌مانند.")
    return RedirectResponse("/packages", status_code=303)


@router.post("/packages/{pid}/toggle", dependencies=[Depends(verify_csrf)])
async def toggle_package(pid: int, request: Request, admin: Administrator = Depends(owner_only),
                         session: AsyncSession = Depends(get_session)):
    pkg = await session.get(Package, pid)
    if pkg:
        pkg.is_active = not pkg.is_active
        log_action(session, admin.id, "package_toggled", f"package:{pid}",
                   "active" if pkg.is_active else "inactive")
        await session.commit()
    return RedirectResponse("/packages", status_code=303)


@router.post("/packages/{pid}/delete", dependencies=[Depends(verify_csrf)])
async def delete_package(pid: int, request: Request, admin: Administrator = Depends(owner_only),
                         session: AsyncSession = Depends(get_session)):
    pkg = await session.get(Package, pid)
    if pkg:
        # Orders keep their own snapshot of volume and price, so unlinking is safe.
        await session.execute(update(Order).where(Order.package_id == pid).values(package_id=None))
        log_action(session, admin.id, "package_deleted", f"package:{pid}",
                   f"{pkg.volume_gb}GB / {pkg.price_toman} toman")
        await session.delete(pkg)
        await session.commit()
        flash(request, "پکیج حذف شد.")
    return RedirectResponse("/packages", status_code=303)


# ---------------- bank cards ----------------

async def _make_default(session: AsyncSession, card: PaymentCard) -> None:
    await session.execute(update(PaymentCard).values(is_default=False))
    card.is_default = True


@router.get("/cards")
async def cards(request: Request, admin: Administrator = Depends(owner_only),
                session: AsyncSession = Depends(get_session)):
    items = (await session.execute(select(PaymentCard).order_by(PaymentCard.id))).scalars().all()
    return render(request, "cards.html", admin, items=items)


@router.post("/cards", dependencies=[Depends(verify_csrf)])
async def add_card(request: Request, bank_name: str = Form(...), holder_name: str = Form(...),
                   card_number: str = Form(...), instructions: str = Form(""),
                   make_default: str = Form(""), admin: Administrator = Depends(owner_only),
                   session: AsyncSession = Depends(get_session)):
    number = parse_card_number(card_number)
    if number is None or not bank_name.strip() or not holder_name.strip():
        flash(request, "نام بانک، نام صاحب کارت و شماره کارت ۱۶ رقمی الزامی است.", "err")
        return RedirectResponse("/cards", status_code=303)
    has_default = (await session.execute(
        select(PaymentCard.id).where(PaymentCard.is_default.is_(True)))).first() is not None
    card = PaymentCard(bank_name=bank_name.strip(), holder_name=holder_name.strip(),
                       card_number=number, instructions=instructions.strip() or None)
    session.add(card)
    await session.flush()
    if make_default or not has_default:
        await _make_default(session, card)
    log_action(session, admin.id, "card_created", f"card:{card.id}", card.bank_name)
    await session.commit()
    flash(request, "کارت اضافه شد.")
    return RedirectResponse("/cards", status_code=303)


@router.post("/cards/{cid}/update", dependencies=[Depends(verify_csrf)])
async def update_card(cid: int, request: Request, bank_name: str = Form(...),
                      holder_name: str = Form(...), card_number: str = Form(...),
                      instructions: str = Form(""), admin: Administrator = Depends(owner_only),
                      session: AsyncSession = Depends(get_session)):
    card = await session.get(PaymentCard, cid)
    number = parse_card_number(card_number)
    if card and (number is None or not bank_name.strip() or not holder_name.strip()):
        flash(request, "اطلاعات کارت معتبر نیست.", "err")
    elif card and number:
        card.bank_name, card.holder_name = bank_name.strip(), holder_name.strip()
        card.card_number, card.instructions = number, instructions.strip() or None
        log_action(session, admin.id, "card_updated", f"card:{cid}")
        await session.commit()
        flash(request, "کارت ذخیره شد.")
    return RedirectResponse("/cards", status_code=303)


@router.post("/cards/{cid}/toggle", dependencies=[Depends(verify_csrf)])
async def toggle_card(cid: int, request: Request, admin: Administrator = Depends(owner_only),
                      session: AsyncSession = Depends(get_session)):
    card = await session.get(PaymentCard, cid)
    if card:
        card.is_active = not card.is_active
        if not card.is_active:
            card.is_default = False
        log_action(session, admin.id, "card_toggled", f"card:{cid}",
                   "active" if card.is_active else "inactive")
        await session.commit()
    return RedirectResponse("/cards", status_code=303)


@router.post("/cards/{cid}/default", dependencies=[Depends(verify_csrf)])
async def default_card(cid: int, request: Request, admin: Administrator = Depends(owner_only),
                       session: AsyncSession = Depends(get_session)):
    card = await session.get(PaymentCard, cid)
    if card and card.is_active:
        await _make_default(session, card)
        log_action(session, admin.id, "card_set_default", f"card:{cid}")
        await session.commit()
        flash(request, "کارت پیش‌فرض تغییر کرد.")
    elif card:
        flash(request, "ابتدا کارت را فعال کنید.", "err")
    return RedirectResponse("/cards", status_code=303)


@router.post("/cards/{cid}/delete", dependencies=[Depends(verify_csrf)])
async def delete_card(cid: int, request: Request, admin: Administrator = Depends(owner_only),
                      session: AsyncSession = Depends(get_session)):
    card = await session.get(PaymentCard, cid)
    if card:
        await session.execute(update(Payment).where(Payment.card_id == cid).values(card_id=None))
        log_action(session, admin.id, "card_deleted", f"card:{cid}", card.bank_name)
        await session.delete(card)
        await session.commit()
        flash(request, "کارت حذف شد.")
    return RedirectResponse("/cards", status_code=303)
