"""Order and manual-payment business logic.

Every state change happens inside one DB transaction. Handlers never change
order/payment status directly; they call these functions.
"""
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.money import toman_to_rial
from app.db.base import utcnow
from app.db.enums import OrderStatus, PaymentStatus, TxType
from app.db.models import (AuditLog, FinancialTransaction, Order, Package, Payment,
                           PaymentCard, User)

_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no look-alike characters


class OrderError(Exception):
    """Base class for expected business-rule failures."""


class InvalidState(OrderError):
    pass


class DuplicateReceipt(OrderError):
    pass


def _aware(dt: datetime) -> datetime:
    # SQLite returns naive datetimes; PostgreSQL returns aware ones.
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def generate_public_id() -> str:
    return "VX-" + "".join(secrets.choice(_ALPHABET) for _ in range(6))


async def expire_if_needed(session: AsyncSession, order: Order) -> bool:
    """Cancel an unpaid order whose time ran out. Returns True if it was cancelled."""
    if (order.status == OrderStatus.PENDING_PAYMENT and order.expires_at
            and _aware(order.expires_at) < utcnow()):
        order.status = OrderStatus.CANCELLED
        await session.commit()
        return True
    return False


async def get_default_card(session: AsyncSession) -> PaymentCard | None:
    res = await session.execute(
        select(PaymentCard).where(PaymentCard.is_active.is_(True))
        .order_by(PaymentCard.is_default.desc(), PaymentCard.id).limit(1))
    return res.scalar_one_or_none()


async def create_or_get_pending_order(session: AsyncSession, user: User, package: Package,
                                      expiry_hours: int) -> tuple[Order, bool]:
    """Create an order, or return the customer's still-valid unpaid order for the same
    package (prevents accidental duplicate orders from double taps)."""
    res = await session.execute(
        select(Order).where(Order.user_id == user.id, Order.package_id == package.id,
                            Order.status == OrderStatus.PENDING_PAYMENT))
    for existing in res.scalars():
        if not await expire_if_needed(session, existing):
            return existing, False

    for _ in range(5):
        order = Order(
            public_id=generate_public_id(), user_id=user.id, package_id=package.id,
            volume_gb=package.volume_gb, price_toman=package.price_toman,
            price_rial=toman_to_rial(package.price_toman),
            expires_at=utcnow() + timedelta(hours=expiry_hours))
        session.add(order)
        try:
            await session.commit()
            return order, True
        except IntegrityError:  # public_id collision: extremely rare, try again
            await session.rollback()
    raise OrderError("could not allocate an order id")


async def get_order_for_user(session: AsyncSession, user: User, public_id: str) -> Order | None:
    """A customer can only ever load their own orders."""
    res = await session.execute(
        select(Order).where(Order.public_id == public_id, Order.user_id == user.id))
    return res.scalar_one_or_none()


async def cancel_order(session: AsyncSession, order: Order) -> None:
    if order.status != OrderStatus.PENDING_PAYMENT:
        raise InvalidState("only unpaid orders can be cancelled by the customer")
    order.status = OrderStatus.CANCELLED
    await session.commit()


async def submit_receipt(session: AsyncSession, order: Order, *, file_id: str,
                         file_unique_id: str, kind: str, card_id: int | None) -> Payment:
    await expire_if_needed(session, order)
    if order.status != OrderStatus.PENDING_PAYMENT:
        raise InvalidState("order is not waiting for a receipt")
    dup = await session.execute(
        select(Payment.id).where(Payment.receipt_file_unique_id == file_unique_id))
    if dup.first():
        raise DuplicateReceipt()
    payment = Payment(order_id=order.id, card_id=card_id, receipt_file_id=file_id,
                      receipt_file_unique_id=file_unique_id, receipt_kind=kind,
                      status=PaymentStatus.AWAITING_REVIEW)
    session.add(payment)
    order.status = OrderStatus.RECEIPT_SUBMITTED
    order.payment_status = PaymentStatus.AWAITING_REVIEW
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise DuplicateReceipt()
    return payment


async def _load_reviewable(session: AsyncSession, payment_id: int) -> tuple[Payment, Order]:
    res = await session.execute(
        select(Payment).where(Payment.id == payment_id).with_for_update())
    payment = res.scalar_one_or_none()
    if payment is None or payment.status != PaymentStatus.AWAITING_REVIEW:
        raise InvalidState("payment is not awaiting review")
    order = await session.get(Order, payment.order_id)
    assert order is not None
    return payment, order


async def approve_payment(session: AsyncSession, payment_id: int,
                          reviewer_telegram_id: int) -> tuple[Payment, Order]:
    """Admin approved the transfer. Revenue is recorded only here, exactly once.
    The order moves straight to 'waiting for procurement' (the manual purchase step)."""
    payment, order = await _load_reviewable(session, payment_id)
    payment.status = PaymentStatus.APPROVED
    payment.reviewed_at = utcnow()
    order.payment_status = PaymentStatus.APPROVED
    order.status = OrderStatus.WAITING_PROCUREMENT
    session.add(FinancialTransaction(order_id=order.id, type=TxType.REVENUE,
                                     amount_toman=order.price_toman,
                                     note=f"payment approved for {order.public_id}"))
    session.add(AuditLog(action="payment_approved", target=order.public_id,
                         detail=f"telegram_admin={reviewer_telegram_id}"))
    await session.commit()
    return payment, order


async def reject_payment(session: AsyncSession, payment_id: int, reviewer_telegram_id: int,
                         reason: str, expiry_hours: int) -> tuple[Payment, Order]:
    """Admin rejected the receipt. The order returns to 'pending payment' so the
    customer can send a correct receipt; its deadline is extended."""
    payment, order = await _load_reviewable(session, payment_id)
    payment.status = PaymentStatus.REJECTED
    payment.rejection_reason = reason
    payment.reviewed_at = utcnow()
    order.payment_status = PaymentStatus.REJECTED
    order.status = OrderStatus.PENDING_PAYMENT
    order.expires_at = utcnow() + timedelta(hours=expiry_hours)
    session.add(AuditLog(action="payment_rejected", target=order.public_id,
                         detail=f"telegram_admin={reviewer_telegram_id}; reason={reason[:200]}"))
    await session.commit()
    return payment, order
