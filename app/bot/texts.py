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


def payment_page(public_id: str, volume_gb: int, price_toman: int, bank: str,
                 holder: str, card_number: str, instructions: str | None,
                 expiry_hours: int) -> str:
    lines = [
        "✅ <b>سفارش شما ثبت شد</b>\n",
        f"🔖 شماره سفارش: <code>{public_id}</code>",
        f"📦 حجم: <b>{volume_gb} گیگابایت</b>",
        f"💰 مبلغ قابل پرداخت: <b>{format_toman(price_toman)}</b>\n",
        "💳 <b>اطلاعات واریز (کارت‌به‌کارت)</b>",
        f"🏦 بانک: {bank}",
        f"👤 به نام: {holder}",
        f"💳 شماره کارت:\n<code>{card_number}</code>\n",
        "ℹ️ در اپلیکیشن بانک مبلغ را به <b>ریال</b> وارد می‌کنید؛ "
        "دکمه «کپی مبلغ به ریال» همان مقدار را برایتان کپی می‌کند.",
    ]
    if instructions:
        lines.append(f"\n📝 {instructions}")
    lines.append(f"\n⏳ این سفارش تا {expiry_hours} ساعت معتبر است. "
                 "پس از واریز، دکمه «ارسال رسید» را بزنید.")
    return "\n".join(lines)


def order_status_text(public_id: str, volume_gb: int, price_toman: int, status,
                      expiration=None, traffic: str | None = None,
                      sub_status: str | None = None) -> str:
    lines = [f"📦 <b>سفارش</b> <code>{public_id}</code>\n",
             f"حجم: {volume_gb} گیگابایت",
             f"مبلغ: {format_toman(price_toman)}",
             f"وضعیت: <b>{STATUS_FA[status]}</b>"]
    manual = []
    if expiration:
        manual.append(f"📅 تاریخ انقضا: {expiration.strftime('%Y-%m-%d')}")
    if traffic:
        manual.append(f"📊 ترافیک باقی‌مانده: {traffic}")
    if sub_status:
        manual.append(f"🔎 وضعیت اشتراک: {sub_status}")
    if manual:
        lines.append("\n" + "\n".join(manual))
        lines.append("<i>(این مقادیر توسط مدیر ثبت شده‌اند و ممکن است به‌روز نباشند.)</i>")
    return "\n".join(lines)


RECEIPT_PROMPT = "📤 لطفاً تصویر رسید پرداخت خود را ارسال کنید."
RECEIPT_WRONG_TYPE = "لطفاً رسید را به‌صورت عکس (یا فایل تصویری/PDF) ارسال کنید."
RECEIPT_RECEIVED = ("✅ رسید شما دریافت شد.\n\nوضعیت پرداخت: <b>در انتظار بررسی مدیر</b>\n"
                    "پس از بررسی، نتیجه به شما اطلاع داده می‌شود.")
RECEIPT_DUPLICATE = "این رسید قبلاً ثبت شده است. لطفاً رسید صحیح را ارسال کنید."
ORDER_NOT_PAYABLE = "این سفارش دیگر قابل پرداخت نیست (منقضی یا لغو شده است)."
NO_PAYMENT_CARD = ("در حال حاضر امکان پرداخت فعال نیست. "
                   "لطفاً کمی بعد دوباره تلاش کنید یا با پشتیبانی در تماس باشید.")
ORDER_CANCELLED = "❌ سفارش لغو شد."
CANNOT_CANCEL = "این سفارش در حال بررسی است و از اینجا قابل لغو نیست. با پشتیبانی تماس بگیرید."

CONFIG_RESEND_FAILED = "ارسال کانفیگ ناموفق بود. لطفاً با پشتیبانی تماس بگیرید."
CONFIG_RESENT = "✅ کانفیگ دوباره ارسال شد."
