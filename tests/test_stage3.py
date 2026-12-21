from datetime import timedelta
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.db.models  # noqa: F401
from app.bot.keyboards.orders import payment_kb
from app.core.text import parse_card_number
from app.db.base import Base, utcnow
from app.db.enums import OrderStatus, PaymentStatus, TxType
from app.db.models import FinancialTransaction, Package, PaymentCard
from app.services import orders as svc
from app.services.users import get_or_create_user


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        yield s
    await engine.dispose()


async def setup(session):
    user = await get_or_create_user(session, SimpleNamespace(id=7, username="u", first_name="U"))
    pkg = Package(volume_gb=30, price_toman=179000)
    session.add(pkg)
    await session.commit()
    return user, pkg


async def test_rial_is_derived_from_toman(session):
    user, pkg = await setup(session)
    order, _ = await svc.create_or_get_pending_order(session, user, pkg, 24)
    assert order.price_toman == 179000 and order.price_rial == 1790000


async def test_double_tap_returns_same_order(session):
    user, pkg = await setup(session)
    o1, c1 = await svc.create_or_get_pending_order(session, user, pkg, 24)
    o2, c2 = await svc.create_or_get_pending_order(session, user, pkg, 24)
    assert o1.id == o2.id and c1 and not c2


async def test_expired_order_is_cancelled_and_new_one_created(session):
    user, pkg = await setup(session)
    o1, _ = await svc.create_or_get_pending_order(session, user, pkg, 24)
    o1.expires_at = utcnow() - timedelta(hours=1)
    await session.commit()
    o2, created = await svc.create_or_get_pending_order(session, user, pkg, 24)
    assert created and o2.id != o1.id and o1.status == OrderStatus.CANCELLED


async def test_other_customer_cannot_load_order(session):
    user, pkg = await setup(session)
    other = await get_or_create_user(session, SimpleNamespace(id=8, username="x", first_name="X"))
    order, _ = await svc.create_or_get_pending_order(session, user, pkg, 24)
    assert await svc.get_order_for_user(session, other, order.public_id) is None


async def test_duplicate_receipt_rejected(session):
    user, pkg = await setup(session)
    order, _ = await svc.create_or_get_pending_order(session, user, pkg, 24)
    await svc.submit_receipt(session, order, file_id="f", file_unique_id="u1",
                             kind="photo", card_id=None)
    assert order.status == OrderStatus.RECEIPT_SUBMITTED
    with pytest.raises(svc.InvalidState):  # already waiting for review
        await svc.submit_receipt(session, order, file_id="f", file_unique_id="u2",
                                 kind="photo", card_id=None)


async def test_same_receipt_file_cannot_be_reused(session):
    user, pkg = await setup(session)
    o1, _ = await svc.create_or_get_pending_order(session, user, pkg, 24)
    await svc.submit_receipt(session, o1, file_id="f", file_unique_id="same",
                             kind="photo", card_id=None)
    pkg2 = Package(volume_gb=10, price_toman=80000)
    session.add(pkg2)
    await session.commit()
    o2, _ = await svc.create_or_get_pending_order(session, user, pkg2, 24)
    with pytest.raises(svc.DuplicateReceipt):
        await svc.submit_receipt(session, o2, file_id="f", file_unique_id="same",
                                 kind="photo", card_id=None)


async def test_approve_records_revenue_once(session):
    user, pkg = await setup(session)
    order, _ = await svc.create_or_get_pending_order(session, user, pkg, 24)
    pay = await svc.submit_receipt(session, order, file_id="f", file_unique_id="u",
                                   kind="photo", card_id=None)
    # pending payment is NOT revenue
    assert (await session.execute(select(func.count(FinancialTransaction.id)))).scalar() == 0
    await svc.approve_payment(session, pay.id, 111)
    assert order.status == OrderStatus.WAITING_PROCUREMENT
    assert order.payment_status == PaymentStatus.APPROVED
    with pytest.raises(svc.InvalidState):
        await svc.approve_payment(session, pay.id, 111)
    tx = (await session.execute(select(FinancialTransaction))).scalars().all()
    assert len(tx) == 1 and tx[0].type == TxType.REVENUE and tx[0].amount_toman == 179000


async def test_reject_returns_order_to_pending(session):
    user, pkg = await setup(session)
    order, _ = await svc.create_or_get_pending_order(session, user, pkg, 24)
    pay = await svc.submit_receipt(session, order, file_id="f", file_unique_id="u",
                                   kind="photo", card_id=None)
    await svc.reject_payment(session, pay.id, 111, "مبلغ اشتباه", 24)
    assert order.status == OrderStatus.PENDING_PAYMENT
    assert pay.rejection_reason == "مبلغ اشتباه"
    assert (await session.execute(select(func.count(FinancialTransaction.id)))).scalar() == 0
    # customer may submit a corrected receipt
    await svc.submit_receipt(session, order, file_id="f2", file_unique_id="u2",
                             kind="photo", card_id=None)


async def test_default_card_selection(session):
    assert await svc.get_default_card(session) is None
    session.add_all([PaymentCard(bank_name="A", holder_name="H", card_number="1" * 16),
                     PaymentCard(bank_name="B", holder_name="H", card_number="2" * 16,
                                 is_default=True),
                     PaymentCard(bank_name="C", holder_name="H", card_number="3" * 16,
                                 is_default=True, is_active=False)])
    await session.commit()
    assert (await svc.get_default_card(session)).bank_name == "B"


async def test_copy_buttons_carry_exact_values(session):
    user, pkg = await setup(session)
    order, _ = await svc.create_or_get_pending_order(session, user, pkg, 24)
    kb = payment_kb(order, "6037000000000000")
    copies = [b.copy_text.text for row in kb.inline_keyboard for b in row if b.copy_text]
    assert copies == ["6037000000000000", "1790000"]


def test_parse_card_number():
    assert parse_card_number("6037 0000-0000 0000") == "6037000000000000"
    assert parse_card_number("۶۰۳۷۰۰۰۰۰۰۰۰۰۰۰۰") == "6037000000000000"
    assert parse_card_number("1234") is None
