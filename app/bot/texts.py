"""All customer-facing Persian texts live here (easy to review and edit)."""
from app.core.money import format_toman
from app.db.enums import OrderStatus

WELCOME = (
    "🌐 <b>به VEXOR NETWORK خوش آمدید!</b>\n\n"
    "با سرویس‌های چندلوکیشنه ما، تجربه‌ای متفاوت از اتصال سریع و پایدار داشته باشید.\n\n"
    "برای خرید سرویس یا مشاهده خدمات، یکی از گزینه‌های زیر را انتخاب کنید."
)

STATUS_FA = {
    OrderStatus.PENDING_PAYMENT: "در انتظار پرداخت",
    OrderStatus.RECEIPT_SUBMITTED: "رسید ارسال شد، در انتظار بررسی",
    OrderStatus.PAYMENT_APPROVED: "پرداخت تأیید شد",
    OrderStatus.WAITING_PROCUREMENT: "در حال تهیه سرویس",
    OrderStatus.CONFIG_PURCHASED: "سرویس تهیه شد",
    OrderStatus.CONFIG_DELIVERED: "سرویس تحویل داده شد",
    OrderStatus.COMPLETED: "تکمیل‌شده",
    OrderStatus.CANCELLED: "لغو شده",
    OrderStatus.REFUND_PENDING: "در انتظار بازگشت وجه",
    OrderStatus.REFUNDED: "بازگشت وجه انجام شد",
}

GUIDE = (
    "ℹ️ <b>راهنمای استفاده</b>\n\n"
    "1️⃣ از منوی اصلی «🛒 خرید سرویس» را بزنید و حجم مورد نظر را انتخاب کنید.\n"
    "2️⃣ سفارش را تأیید کنید و مبلغ را کارت‌به‌کارت واریز کنید.\n"
    "3️⃣ تصویر رسید پرداخت را در ربات ارسال کنید.\n"
    "4️⃣ پس از بررسی و تأیید پرداخت توسط مدیر، سرویس شما تهیه و در همین ربات برایتان ارسال می‌شود.\n\n"
    "در صورت هرگونه مشکل از بخش «🎧 پشتیبانی» استفاده کنید."
)


def no_packages() -> str:
    return "در حال حاضر پکیجی برای فروش فعال نیست. لطفاً بعداً دوباره سر بزنید."


def packages_title() -> str:
    return "🛒 <b>خرید سرویس</b>\n\nحجم مورد نظر خود را انتخاب کنید:"


def package_summary(volume_gb: int, price_toman: int, description: str | None) -> str:
    lines = [
        "📋 <b>خلاصه سفارش</b>\n",
        f"📦 حجم: <b>{volume_gb} گیگابایت</b>",
        f"💰 قیمت: <b>{format_toman(price_toman)}</b>",
    ]
    if description:
        lines.append(f"\n{description}")
    return "\n".join(lines)


def support_text(username: str) -> str:
    return (f"🎧 <b>پشتیبانی</b>\n\nبرای ارتباط با پشتیبانی به آیدی "
            f"@{username} پیام بدهید.")


def channel_not_set() -> str:
    return "📢 کانال رسمی هنوز تنظیم نشده است."


def my_orders_empty() -> str:
    return "📦 هنوز سفارشی ثبت نکرده‌اید."


def testimonials_empty() -> str:
    return "💚 هنوز نظری برای نمایش منتشر نشده است."
