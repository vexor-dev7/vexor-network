from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.db.models import Package
from app.core.money import format_toman


def valid_url(url: str) -> bool:
    return url.startswith(("https://", "http://")) and "PLACEHOLDER" not in url


def main_menu_kb(channel_url: str = "") -> InlineKeyboardMarkup:
    channel_btn = (Btn(text="📢 کانال رسمی", url=channel_url) if valid_url(channel_url)
                   else Btn(text="📢 کانال رسمی", callback_data="menu:channel"))
    return InlineKeyboardMarkup(inline_keyboard=[
        [Btn(text="🛒 خرید سرویس", callback_data="menu:buy"),
         Btn(text="📦 سرویس‌های من", callback_data="menu:orders")],
        [Btn(text="💚 رضایت مشتریان", callback_data="menu:testimonials"),
         Btn(text="🎧 پشتیبانی", callback_data="menu:support")],
        [channel_btn, Btn(text="ℹ️ راهنمای استفاده", callback_data="menu:guide")],
    ])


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


def package_detail_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [Btn(text="🔙 بازگشت به پکیج‌ها", callback_data="menu:buy")],
        [Btn(text="🏠 منوی اصلی", callback_data="menu:main")]])
