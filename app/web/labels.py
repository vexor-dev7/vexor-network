from datetime import timezone
from zoneinfo import ZoneInfo

from app.bot.texts import STATUS_FA  # noqa: F401  (re-exported for templates)
from app.core.money import format_toman
from app.db.enums import AdminRole, PaymentStatus

PAYMENT_FA = {
    PaymentStatus.UNPAID: "پرداخت‌نشده",
    PaymentStatus.AWAITING_REVIEW: "در انتظار بررسی مدیر",
    PaymentStatus.APPROVED: "تأیید شده",
    PaymentStatus.REJECTED: "رد شده",
}
ROLE_FA = {AdminRole.OWNER: "مالک", AdminRole.OPERATOR: "اپراتور", AdminRole.SUPPORT: "پشتیبان"}
_TEHRAN = ZoneInfo("Asia/Tehran")


def dt(value) -> str:
    if not value:
        return "—"
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(_TEHRAN).strftime("%Y-%m-%d %H:%M")


def toman(value: int) -> str:
    return format_toman(int(value))
