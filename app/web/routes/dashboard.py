from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_session
from app.db.enums import AdminRole, OrderStatus
from app.db.models import (Administrator, FinancialTransaction, Order, Payment, Supplier,
                           SupplierPurchase, User)
from app.services.fulfillment import delivery_queue_state, get_latest_config
from app.services.audit import log_action
from app.services.stats import dashboard_stats
from app.web.deps import (ALL_ROLES, flash, like_pattern, render, require_role, verify_csrf)

router = APIRouter()
PAGE = 25


@router.get("/")
async def dashboard(request: Request, admin: Administrator = Depends(require_role(*ALL_ROLES)),
                    session: AsyncSession = Depends(get_session)):
    return render(request, "dashboard.html", admin, stats=await dashboard_stats(session))


@router.get("/orders")
async def orders(request: Request, q: str = "", status: str = "", page: int = 1,
                 admin: Administrator = Depends(require_role(*ALL_ROLES)),
                 session: AsyncSession = Depends(get_session)):
    page = max(page, 1)
    stmt = select(Order, User).join(User, Order.user_id == User.id)
    try:
        status_filter = OrderStatus(status) if status else None
    except ValueError:
        status_filter = None
    if status_filter:
        stmt = stmt.where(Order.status == status_filter)
    q = q.strip()
    if q:
        pat = like_pattern(q)
        conds = [Order.public_id.ilike(pat, escape="\\"), User.username.ilike(pat, escape="\\"),
                 User.first_name.ilike(pat, escape="\\")]
        if q.isdigit():
            conds.append(User.telegram_id == int(q))
        stmt = stmt.where(or_(*conds))
    rows = (await session.execute(
        stmt.order_by(Order.created_at.desc()).limit(PAGE + 1).offset((page - 1) * PAGE))).all()
    return render(request, "orders.html", admin, rows=rows[:PAGE], q=q,
                  status=status_filter.value if status_filter else "",
                  page=page, has_next=len(rows) > PAGE)


@router.get("/orders/{public_id}")
async def order_detail(public_id: str, request: Request,
                       admin: Administrator = Depends(require_role(*ALL_ROLES)),
                       session: AsyncSession = Depends(get_session)):
    order = (await session.execute(select(Order).where(Order.public_id == public_id))
             ).scalar_one_or_none()
    if order is None:
        flash(request, "سفارش پیدا نشد.", "err")
        return RedirectResponse("/orders", status_code=303)
    user = await session.get(User, order.user_id)
    payments = (await session.execute(select(Payment).where(Payment.order_id == order.id)
                                      .order_by(Payment.created_at))).scalars().all()
    txs = (await session.execute(select(FinancialTransaction)
                                 .where(FinancialTransaction.order_id == order.id)
                                 .order_by(FinancialTransaction.created_at))).scalars().all()
    purchase = (await session.execute(
        select(SupplierPurchase, Supplier.name)
        .outerjoin(Supplier, SupplierPurchase.supplier_id == Supplier.id)
        .where(SupplierPurchase.order_id == order.id)
        .order_by(SupplierPurchase.id.desc()).limit(1))).first()
    config = await get_latest_config(session, order.id)
    pending, failed = (await delivery_queue_state(session, config.id)) if config else (0, 0)
    return render(request, "order_detail.html", admin, order=order, user=user,
                  payments=payments, txs=txs, purchase=purchase, config=config,
                  pending=pending, failed=failed,
                  can_ops=admin.role in (AdminRole.OWNER, AdminRole.OPERATOR),
                  waiting_procurement=order.status == OrderStatus.WAITING_PROCUREMENT)


@router.get("/customers")
async def customers(request: Request, q: str = "", page: int = 1,
                    admin: Administrator = Depends(require_role(*ALL_ROLES)),
                    session: AsyncSession = Depends(get_session)):
    page = max(page, 1)
    stmt = (select(User, func.count(Order.id)).outerjoin(Order, Order.user_id == User.id)
            .group_by(User.id))
    q = q.strip()
    if q:
        pat = like_pattern(q)
        conds = [User.username.ilike(pat, escape="\\"), User.first_name.ilike(pat, escape="\\")]
        if q.isdigit():
            conds.append(User.telegram_id == int(q))
        stmt = stmt.where(or_(*conds))
    rows = (await session.execute(
        stmt.order_by(User.created_at.desc()).limit(PAGE + 1).offset((page - 1) * PAGE))).all()
    return render(request, "customers.html", admin, rows=rows[:PAGE], q=q, page=page,
                  has_next=len(rows) > PAGE)


@router.get("/customers/{user_id}")
async def customer_detail(user_id: int, request: Request,
                          admin: Administrator = Depends(require_role(*ALL_ROLES)),
                          session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    if user is None:
        flash(request, "مشتری پیدا نشد.", "err")
        return RedirectResponse("/customers", status_code=303)
    orders_ = (await session.execute(select(Order).where(Order.user_id == user.id)
                                     .order_by(Order.created_at.desc()))).scalars().all()
    return render(request, "customer_detail.html", admin, user=user, orders=orders_)


@router.post("/customers/{user_id}/block", dependencies=[Depends(verify_csrf)])
async def toggle_block(user_id: int, request: Request,
                       admin: Administrator = Depends(require_role(AdminRole.OWNER,
                                                                   AdminRole.OPERATOR)),
                       session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    if user is not None:
        user.is_blocked = not user.is_blocked
        log_action(session, admin.id, "user_blocked" if user.is_blocked else "user_unblocked",
                   target=str(user.telegram_id))
        await session.commit()
        flash(request, "کاربر مسدود شد." if user.is_blocked else "مسدودیت کاربر برداشته شد.")
    return RedirectResponse(f"/customers/{user_id}", status_code=303)
