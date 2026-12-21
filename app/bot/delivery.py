"""Sends a stored (encrypted) config to the customer who owns the order. The config is
never written to application logs."""
import base64
import html

from aiogram.types import BufferedInputFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decrypt_secret
from app.db.base import utcnow
from app.db.enums import OrderStatus
from app.db.models import DeliveryEvent, Order, User, VPNConfiguration

INLINE_LIMIT = 3000  # longer configs are sent as a .txt file (Telegram text limit is 4096)
DEFAULT_INSTRUCTIONS = ("کانفیگ بالا را کپی کنید و در برنامه‌ی کلاینت سازگار با آن "
                        "(طبق راهنمای ارائه‌شده) وارد کنید. در صورت نیاز به کمک با پشتیبانی تماس بگیرید.")


def render_delivery_text(public_id: str, volume_gb: int, config_text: str,
                         instructions: str | None, support_username: str
                         ) -> tuple[str, bytes | None]:
    """Returns (message, file_bytes). file_bytes is set when the config is too long."""
    as_file = len(config_text) > INLINE_LIMIT
    config_block = ("📎 کانفیگ در فایل زیر ارسال می‌شود." if as_file
                    else f"<code>{html.escape(config_text)}</code>")
    text = (
        "✅ <b>سرویس شما آماده است!</b>\n\n"
        f"🔖 سفارش: <code>{public_id}</code>\n"
        f"📦 حجم: <b>{volume_gb} گیگابایت</b>\n\n"
        f"🔐 <b>کانفیگ شما:</b>\n{config_block}\n\n"
        f"📘 <b>راهنمای نصب:</b>\n{html.escape(instructions or DEFAULT_INSTRUCTIONS)}\n\n"
        f"🎧 پشتیبانی: @{support_username}\n"
        "⚠️ کانفیگ را با دیگران به اشتراک نگذارید.")
    return text, (config_text.encode() if as_file else None)


async def deliver_config(bot, session: AsyncSession, config_id: int, *,
                         expected_telegram_id: int | None = None,
                         admin_id: int | None = None) -> None:
    config = await session.get(VPNConfiguration, config_id)
    if config is None:
        raise LookupError("config not found")
    order = await session.get(Order, config.order_id)
    user = await session.get(User, order.user_id)  # type: ignore[union-attr]
    assert order is not None and user is not None
    # safety: a config can only ever go to the customer who owns the order
    if expected_telegram_id is not None and expected_telegram_id != user.telegram_id:
        raise PermissionError("recipient does not own this order")

    plain = decrypt_secret(config.config_encrypted)
    text, file_bytes = render_delivery_text(
        order.public_id, order.volume_gb, plain, config.instructions,
        get_settings().support_username.lstrip("@"))
    await bot.send_message(user.telegram_id, text)
    if file_bytes:
        await bot.send_document(user.telegram_id,
                                BufferedInputFile(file_bytes, filename=f"{order.public_id}.txt"))
    if config.qr_encrypted:
        qr = base64.b64decode(decrypt_secret(config.qr_encrypted))
        await bot.send_photo(user.telegram_id, BufferedInputFile(qr, filename="qr.png"),
                             caption="QR Code")

    now = utcnow()
    config.delivered_at = now
    config.delivery_count = (config.delivery_count or 0) + 1
    session.add(DeliveryEvent(config_id=config.id, telegram_id=user.telegram_id,
                              admin_id=admin_id, success=True))
    if order.status == OrderStatus.CONFIG_PURCHASED:
        order.status = OrderStatus.CONFIG_DELIVERED
        order.delivered_at = now
    await session.commit()


async def record_failed_delivery(session: AsyncSession, config_id: int,
                                 telegram_id: int) -> None:
    session.add(DeliveryEvent(config_id=config_id, telegram_id=telegram_id, success=False))
    await session.commit()
