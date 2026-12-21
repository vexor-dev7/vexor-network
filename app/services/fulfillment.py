"""Manual procurement: the admin buys a config from an external supplier, then records
it here. No supplier API is used or invented. Secrets are stored encrypted."""
import base64
import json
import time
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import encrypt_secret
from app.db.enums import OrderStatus, TxType
from app.db.models import (AuditLog, FinancialTransaction, Notification, Order, Supplier,
                           SupplierPurchase, User, VPNConfiguration)
from app.services.orders import InvalidState

MAX_DELIVERY_ATTEMPTS = 5
MAX_QR_BYTES = 2 * 1024 * 1024
_PNG = b"\x89PNG\r\n\x1a\n"
_JPEG = b"\xff\xd8\xff"


def is_supported_image(data: bytes) -> bool:
    return data.startswith(_PNG) or data.startswith(_JPEG)


async def get_latest_config(session: AsyncSession, order_id: int) -> VPNConfiguration | None:
    res = await session.execute(select(VPNConfiguration)
                                .where(VPNConfiguration.order_id == order_id)
                                .order_by(VPNConfiguration.id.desc()).limit(1))
    return res.scalar_one_or_none()


async def record_procurement(session: AsyncSession, order: Order, *, supplier_name: str,
                             supplier_reference: str | None, cost_toman: int,
                             purchased_at: datetime, config_text: str,
                             instructions: str | None, qr_bytes: bytes | None,
                             admin_id: int | None) -> VPNConfiguration:
    """One transaction: supplier purchase + encrypted config + supplier-cost transaction
    + order status 'configuration purchased'."""
    if order.status != OrderStatus.WAITING_PROCUREMENT:
        raise InvalidState("order is not waiting for procurement")
    name = supplier_name.strip()
    supplier = (await session.execute(
        select(Supplier).where(func.lower(Supplier.name) == name.lower()))).scalar_one_or_none()
    if supplier is None:
        supplier = Supplier(name=name)
        session.add(supplier)
        await session.flush()
    session.add(SupplierPurchase(order_id=order.id, supplier_id=supplier.id,
                                 cost_toman=cost_toman, volume_gb=order.volume_gb,
                                 supplier_reference=(supplier_reference or "").strip() or None,
                                 purchased_at=purchased_at))
    config = VPNConfiguration(
        order_id=order.id, config_encrypted=encrypt_secret(config_text.strip()),
        qr_encrypted=(encrypt_secret(base64.b64encode(qr_bytes).decode()) if qr_bytes else None),
        instructions=(instructions or "").strip() or None)
    session.add(config)
    session.add(FinancialTransaction(order_id=order.id, type=TxType.SUPPLIER_COST,
                                     amount_toman=cost_toman,
                                     note=f"supplier: {name}"))
    order.status = OrderStatus.CONFIG_PURCHASED
    # audit detail intentionally contains NO config text
    session.add(AuditLog(admin_id=admin_id, action="procurement_recorded",
                         target=order.public_id, detail=f"supplier={name}; cost={cost_toman}"))
    await session.commit()
    return config


async def enqueue_delivery(session: AsyncSession, order: Order,
                           config: VPNConfiguration) -> bool:
    """Queue delivery for the bot worker. Double clicks within the same minute are
    collapsed by the unique dedup key. The queue row holds only the config id."""
    user = await session.get(User, order.user_id)
    assert user is not None
    key = f"deliver:{config.id}:{int(time.time() // 60)}"
    session.add(Notification(dedup_key=key, recipient_telegram_id=user.telegram_id,
                             kind="config_delivery",
                             payload=json.dumps({"config_id": config.id})))
    try:
        await session.commit()
        return True
    except IntegrityError:
        await session.rollback()
        return False


async def delivery_queue_state(session: AsyncSession, config_id: int) -> tuple[int, int]:
    """(pending, failed) queue rows for this config."""
    base = select(func.count(Notification.id)).where(
        Notification.kind == "config_delivery",
        Notification.dedup_key.like(f"deliver:{config_id}:%"),
        Notification.sent_at.is_(None))
    pending = (await session.execute(
        base.where(Notification.attempts < MAX_DELIVERY_ATTEMPTS))).scalar() or 0
    failed = (await session.execute(
        base.where(Notification.attempts >= MAX_DELIVERY_ATTEMPTS))).scalar() or 0
    return int(pending), int(failed)


def set_manual_info(order: Order, expiration: datetime | None, traffic: str | None,
                    status_text: str | None) -> None:
    """Values here are typed in by an admin; there is no supplier API to confirm them."""
    order.manual_expiration_date = expiration
    order.manual_remaining_traffic = (traffic or "").strip()[:64] or None
    order.manual_subscription_status = (status_text or "").strip()[:64] or None
