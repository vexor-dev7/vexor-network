import os

from cryptography.fernet import Fernet

os.environ["CONFIG_ENCRYPTION_KEY"] = Fernet.generate_key().decode()

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import app.db.models  # noqa: F401,E402
from app.bot.delivery import deliver_config, render_delivery_text  # noqa: E402
from app.bot.worker import process_outbox  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.security import decrypt_secret  # noqa: E402
from app.db.base import Base, utcnow  # noqa: E402
from app.db.enums import OrderStatus, TxType  # noqa: E402
from app.db.models import (DeliveryEvent, FinancialTransaction, Notification, Package,  # noqa: E402
                           VPNConfiguration)
from app.services import fulfillment as f  # noqa: E402
from app.services import orders as osvc  # noqa: E402
from app.services.stats import dashboard_stats  # noqa: E402
from app.services.users import get_or_create_user  # noqa: E402

get_settings.cache_clear()
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


class FakeBot:
    def __init__(self, fail=False):
        self.fail, self.sent = fail, []

    async def send_message(self, chat_id, text, **kw):
        if self.fail:
            raise RuntimeError("boom")
        self.sent.append(("msg", chat_id, text))

    async def send_document(self, chat_id, document, **kw):
        self.sent.append(("doc", chat_id, None))

    async def send_photo(self, chat_id, photo, **kw):
        self.sent.append(("photo", chat_id, None))


@pytest_asyncio.fixture
async def sm():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def approved_order(session, tg_id=7):
    user = await get_or_create_user(session, SimpleNamespace(id=tg_id, username="u", first_name="U"))
    pkg = Package(volume_gb=30, price_toman=179000)
    session.add(pkg)
    await session.commit()
    order, _ = await osvc.create_or_get_pending_order(session, user, pkg, 24)
    pay = await osvc.submit_receipt(session, order, file_id="f", file_unique_id=f"u{tg_id}",
                                    kind="photo", card_id=None)
    await osvc.approve_payment(session, pay.id, 1)
    return order


async def procure(session, order, qr=None, text="vless://secret-config"):
    return await f.record_procurement(
        session, order, supplier_name="Sup", supplier_reference="R1", cost_toman=100000,
        purchased_at=utcnow(), config_text=text, instructions=None, qr_bytes=qr, admin_id=None)


async def test_procurement_encrypts_and_records_cost(sm):
    async with sm() as s:
        order = await approved_order(s)
        config = await procure(s, order, qr=PNG)
        assert order.status == OrderStatus.CONFIG_PURCHASED
        assert "secret-config" not in config.config_encrypted
        assert decrypt_secret(config.config_encrypted) == "vless://secret-config"
        assert config.qr_encrypted
        txs = (await s.execute(select(FinancialTransaction))).scalars().all()
        assert {t.type for t in txs} == {TxType.REVENUE, TxType.SUPPLIER_COST}
        stats = await dashboard_stats(s)
        assert stats["profit"] == 179000 - 100000
        with pytest.raises(osvc.InvalidState):  # cannot procure twice
            await procure(s, order)


async def test_enqueue_deduplicates_double_click(sm):
    async with sm() as s:
        order = await approved_order(s)
        config = await procure(s, order)
        assert await f.enqueue_delivery(s, order, config) is True
        assert await f.enqueue_delivery(s, order, config) is False
        assert (await f.delivery_queue_state(s, config.id)) == (1, 0)


async def test_delivery_goes_only_to_owner_and_updates_state(sm):
    async with sm() as s:
        order = await approved_order(s, tg_id=7)
        config = await procure(s, order, qr=PNG)
        bot = FakeBot()
        with pytest.raises(PermissionError):
            await deliver_config(bot, s, config.id, expected_telegram_id=999)
        assert bot.sent == []
        await deliver_config(bot, s, config.id, expected_telegram_id=7)
        assert [k for k, *_ in bot.sent] == ["msg", "photo"]
        assert all(chat == 7 for _, chat, _ in bot.sent)
        assert order.status == OrderStatus.CONFIG_DELIVERED and order.delivered_at
        cfg = (await s.execute(select(VPNConfiguration))).scalar_one()
        assert cfg.delivery_count == 1
        assert len((await s.execute(select(DeliveryEvent))).scalars().all()) == 1


async def test_outbox_sends_then_retries_then_gives_up(sm):
    async with sm() as s:
        order = await approved_order(s)
        config = await procure(s, order)
        await f.enqueue_delivery(s, order, config)
    ok_bot = FakeBot()
    assert await process_outbox(ok_bot, sm) == 1
    async with sm() as s:
        n = (await s.execute(select(Notification))).scalar_one()
        assert n.sent_at is not None
    assert await process_outbox(ok_bot, sm) == 0  # nothing is sent twice


async def test_outbox_failure_counts_attempts(sm):
    async with sm() as s:
        order = await approved_order(s)
        config = await procure(s, order)
        await f.enqueue_delivery(s, order, config)
    bad = FakeBot(fail=True)
    for _ in range(f.MAX_DELIVERY_ATTEMPTS + 2):
        await process_outbox(bad, sm)
    async with sm() as s:
        n = (await s.execute(select(Notification))).scalar_one()
        assert n.sent_at is None and n.attempts == f.MAX_DELIVERY_ATTEMPTS
        assert (await f.delivery_queue_state(s, config.id)) == (0, 1)
        events = (await s.execute(select(DeliveryEvent))).scalars().all()
        assert [e.success for e in events] == [False]


def test_long_config_becomes_a_file():
    text, file_bytes = render_delivery_text("VX-1", 30, "x" * 4000, None, "VEXOR_IT")
    assert file_bytes and "xxxx" not in text
    short, none = render_delivery_text("VX-1", 30, "a<b>", None, "VEXOR_IT")
    assert none is None and "a&lt;b&gt;" in short and "@VEXOR_IT" in short


def test_image_validation():
    assert f.is_supported_image(PNG) and f.is_supported_image(b"\xff\xd8\xff\xe0abc")
    assert not f.is_supported_image(b"<script>alert(1)</script>")
