import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from app.core.config import get_settings

log = logging.getLogger(__name__)


async def notify_admins(bot: Bot, text: str, reply_markup=None) -> None:
    ids = get_settings().admin_ids
    if not ids:
        log.warning("ADMIN_TELEGRAM_IDS is empty; nobody can be notified")
    for admin_id in ids:
        try:
            await bot.send_message(admin_id, text, reply_markup=reply_markup)
        except TelegramAPIError:
            log.warning("could not notify admin %s (has this admin pressed /start?)", admin_id)


async def send_receipt_to_admins(bot: Bot, kind: str, file_id: str, caption: str,
                                 reply_markup) -> None:
    for admin_id in get_settings().admin_ids:
        try:
            if kind == "photo":
                await bot.send_photo(admin_id, file_id, caption=caption, reply_markup=reply_markup)
            else:
                await bot.send_document(admin_id, file_id, caption=caption,
                                        reply_markup=reply_markup)
        except TelegramAPIError:
            log.warning("could not send receipt to admin %s", admin_id)


async def notify_user(bot: Bot, telegram_id: int, text: str, reply_markup=None) -> bool:
    try:
        await bot.send_message(telegram_id, text, reply_markup=reply_markup)
        return True
    except TelegramAPIError:
        log.warning("could not message customer %s", telegram_id)
        return False
