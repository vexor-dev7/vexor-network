from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import OrderStatus, PaymentStatus, TxType
from app.db.models import FinancialTransaction, Order, Payment, User


async def _count(session: AsyncSession, stmt) -> int:
    return int((await session.execute(stmt)).scalar() or 0)


async def _sum_tx(session: AsyncSession, tx_type: TxType) -> int:
    res = await session.execute(
        select(func.coalesce(func.sum(FinancialTransaction.amount_toman), 0))
        .where(FinancialTransaction.type == tx_type))
    return int(res.scalar() or 0)


async def dashboard_stats(session: AsyncSession) -> dict:
    by_status = lambda *st: select(func.count(Order.id)).where(Order.status.in_(st))  # noqa: E731
    revenue = await _sum_tx(session, TxType.REVENUE)
    supplier_cost = await _sum_tx(session, TxType.SUPPLIER_COST)
    expenses = await _sum_tx(session, TxType.EXPENSE)
    refunds = await _sum_tx(session, TxType.REFUND)
    return {
        "customers": await _count(session, select(func.count(User.id))),
        "orders": await _count(session, select(func.count(Order.id))),
        "pending_payments": await _count(session, by_status(OrderStatus.RECEIPT_SUBMITTED)),
        "approved_payments": await _count(
            session, select(func.count(Payment.id)).where(Payment.status == PaymentStatus.APPROVED)),
        "waiting_procurement": await _count(session, by_status(OrderStatus.WAITING_PROCUREMENT)),
        "awaiting_delivery": await _count(session, by_status(OrderStatus.CONFIG_PURCHASED)),
        "completed": await _count(session, by_status(OrderStatus.CONFIG_DELIVERED,
                                                     OrderStatus.COMPLETED)),
        "revenue": revenue,
        "supplier_cost": supplier_cost,
        # Profit = Customer Payment - Supplier Cost - Additional Expenses - Refunds
        "profit": revenue - supplier_cost - expenses - refunds,
    }
