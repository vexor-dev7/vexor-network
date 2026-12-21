"""Outbox worker: sends queued notifications (e.g. config deliveries requested from the
web panel). Queue lives in the database, so nothing is lost on restart."""
import asyncio
import json
import logging

from sqlalchemy import select

from app.bot.delivery import deliver_config, record_failed_delivery
from app.bot.notify import notify_admins
from app.db.base import utcnow
from app.db.models import Notification, Order, VPNConfiguration
from app.services.fulfillment import MAX_DELIVERY_ATTEMPTS

log = logging.getLogger(__name__)


async def _on_final_failure(bot, session, kind: str, payload: str | None,
                            telegram_id: int) -> None:
    if kind != "config_delivery":
        return
    config_id = json.loads(payload or "{}").get("config_id")
    config = await session.get(VPNConfiguration, config_id) if config_id else None
    if config is None:
        return
    order = await session.get(Order, config.order_id)
    await record_failed_delivery(session, config.id, telegram_id)
    await notify_admins(bot, f"⚠️ ارسال کانفیگ سفارش <code>{order.public_id}</code> "  # type: ignore
                             "ناموفق بود (شاید مشتری ربات را مسدود کرده). از پنل دوباره تلاش کنید.")


async def process_outbox(bot, sessionmaker, batch: int = 20) -> int:
    handled = 0
    async with sessionmaker() as session:
        ids = (await session.execute(
            select(Notification.id).where(
                Notification.sent_at.is_(None),
                Notification.attempts < MAX_DELIVERY_ATTEMPTS,
                Notification.send_after <= utcnow()).order_by(Notification.id).limit(batch)
        )).scalars().all()
        for nid in ids:
            n = await session.get(Notification, nid, with_for_update=True)
            if n is None or n.sent_at is not None or n.attempts >= MAX_DELIVERY_ATTEMPTS:
                await session.rollback()
                continue
            kind, payload, tg_id = n.kind, n.payload, n.recipient_telegram_id
            try:
                data = json.loads(payload or "{}")
                n.sent_at = utcnow()  # committed together with the delivery, or rolled back
                if kind == "config_delivery":
                    await deliver_config(bot, session, data["config_id"],
                                         expected_telegram_id=tg_id)
                elif kind == "text":
                    await bot.send_message(tg_id, data["text"])
                    await session.commit()
                else:
                    raise ValueError("unknown notification kind")
                handled += 1
            except Exception as exc:  # log only the type: messages could echo secrets
                await session.rollback()
                log.warning("outbox item %s failed: %s", nid, type(exc).__name__)
                n = await session.get(Notification, nid)
                n.attempts += 1  # type: ignore[union-attr]
                final = n.attempts >= MAX_DELIVERY_ATTEMPTS  # type: ignore[union-attr]
                await session.commit()
                if final:
                    await _on_final_failure(bot, session, kind, payload, tg_id)
    return handled


async def outbox_loop(bot, sessionmaker, interval: float = 3.0) -> None:
    while True:
        try:
            await process_outbox(bot, sessionmaker)
        except Exception as exc:
            log.error("outbox loop error: %s", type(exc).__name__)
        await asyncio.sleep(interval)
