from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.db.models import Package
from app.services import settings as bot_settings
from app.core.money import format_toman


def valid_url(url: str) -> bool:
    return url.startswith(("https://", "http://")) and "PLACEHOLDER" not in url


def main_menu_kb(channel_url: str = "") -> InlineKeyboardMarkup:
    v = bot_settings.current or bot_settings.defaults()
    url = v["channel_url"]
    items = []
    for key in bot_settings.BUTTONS:
        if v[f"show_{key}"] != "1":
            continue
        if key == "channel" and valid_url(url):
            items.append(Btn(text=v["btn_channel"], url=url))
        else:
            items.append(Btn(text=v[f"btn_{key}"], callback_data=f"menu:{key}"))
    return InlineKeyboardMarkup(inline_keyboard=[items[i:i + 2] for i in range(0, len(items), 2)])


def back_to_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [Btn(text="🏠 منوی اصلی", callback_data="menu:main")]])


def support_kb(username: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [Btn(text="💬 ارسال پیام به پشتیبانی", url=f"https://t.me/{username}")],
        [Btn(text="🏠 منوی اصلی", callback_data="menu:main")]])


def packages_kb(packages: list[Package]) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for p in packages:
        b.button(text=f"📦 {p.volume_gb} گیگابایت — {format_toman(p.price_toman)}",
                 callback_data=f"pkg:{p.id}")
    b.button(text="🏠 منوی اصلی", callback_data="menu:main")
    b.adjust(1)
    return b.as_markup()
