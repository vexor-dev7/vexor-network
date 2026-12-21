from aiogram.types import CopyTextButton, InlineKeyboardButton as Btn, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.db.models import Order


def confirm_order_kb(package_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [Btn(text="✅ تأیید و ثبت سفارش", callback_data=f"order:new:{package_id}")],
        [Btn(text="🔙 بازگشت به پکیج‌ها", callback_data="menu:buy")],
        [Btn(text="🏠 منوی اصلی", callback_data="menu:main")]])


def payment_kb(order: Order, card_number: str) -> InlineKeyboardMarkup:
    """The two copy buttons use Telegram's native copy-to-clipboard button.
    The card number is also shown in the message as tap-to-copy text (fallback)."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [Btn(text="📋 کپی شماره کارت", copy_text=CopyTextButton(text=card_number))],
        [Btn(text="💰 کپی مبلغ به ریال",
             copy_text=CopyTextButton(text=str(order.price_rial)))],
        [Btn(text="📤 ارسال رسید", callback_data=f"order:receipt:{order.public_id}")],
        [Btn(text="❌ لغو سفارش", callback_data=f"order:cancel:{order.public_id}")],
        [Btn(text="🏠 منوی اصلی", callback_data="menu:main")]])


def my_orders_kb(orders: list[Order]) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for o in orders:
        b.button(text=f"{o.public_id} — {o.volume_gb} گیگابایت",
                 callback_data=f"order:view:{o.public_id}")
    b.button(text="🏠 منوی اصلی", callback_data="menu:main")
    b.adjust(1)
    return b.as_markup()


def order_view_kb(config_order_id: str | None = None) -> InlineKeyboardMarkup:
    rows = []
    if config_order_id:
        rows.append([Btn(text="📥 دریافت دوباره کانفیگ",
                         callback_data=f"order:config:{config_order_id}")])
    rows += [[Btn(text="🔙 سرویس‌های من", callback_data="menu:orders")],
             [Btn(text="🏠 منوی اصلی", callback_data="menu:main")]]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_review_kb(payment_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        Btn(text="✅ تأیید پرداخت", callback_data=f"pay:ok:{payment_id}"),
        Btn(text="❌ رد پرداخت", callback_data=f"pay:no:{payment_id}")]])


def retry_receipt_kb(public_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [Btn(text="📤 ارسال رسید جدید", callback_data=f"order:view:{public_id}")]])
