"""Bot texts and menu buttons that the owner can edit from the panel."""
from html.parser import HTMLParser

from sqlalchemy import select

from app.bot import texts
from app.core.config import get_settings
from app.db.models import ApplicationSetting

WELCOME = ("🌐 سلام، به <b>VEXOR NETWORK</b> خوش اومدی!\n\n"
           "🚀 سرویس VPN با حجم ۱۰ تا ۱۰۰ گیگ\n"
           "🌍 آلمان، فنلاند، هلند، آمریکا، سوئد، فرانسه\n"
           "🎧 پشتیبانی: @VEXOR_IT\n\n"
           "برای خرید، دکمه‌ی «🛒 خرید سرویس» رو بزن 👇")

# key: (label in panel, default)
TEXTS = {
    "WELCOME": ("پیام شروع", WELCOME),
    "GUIDE": ("راهنمای استفاده", texts.GUIDE),
    "RECEIPT_PROMPT": ("درخواست رسید", texts.RECEIPT_PROMPT),
    "RECEIPT_RECEIVED": ("رسید دریافت شد", texts.RECEIPT_RECEIVED),
}
BUTTONS = {"buy": "🛒 خرید سرویس", "orders": "📦 سرویس‌های من",
           "testimonials": "💚 رضایت مشتریان", "support": "🎧 پشتیبانی",
           "channel": "📢 کانال رسمی", "guide": "ℹ️ راهنمای استفاده"}


def defaults() -> dict[str, str]:
    env = get_settings()
    d = {k: v[1] for k, v in TEXTS.items()}
    for k, label in BUTTONS.items():
        d[f"btn_{k}"] = label
        d[f"show_{k}"] = "1"
    d["support_username"] = env.support_username
    d["channel_url"] = env.official_channel_url
    return d


# Current values as seen by the bot process (refreshed on every update).
current: dict[str, str] = {}


async def load(session) -> dict[str, str]:
    values = defaults()
    for row in (await session.execute(select(ApplicationSetting))).scalars():
        values[row.key] = row.value
    return values


async def refresh(session) -> None:
    current.update(await load(session))
    for key in TEXTS:
        setattr(texts, key, current[key])


class _Tags(HTMLParser):
    ALLOWED = {"b", "i", "u", "s", "code"}

    def __init__(self):
        super().__init__()
        self.stack, self.ok = [], True

    def handle_starttag(self, tag, attrs):
        if tag not in self.ALLOWED or attrs:
            self.ok = False
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.ok = False


def valid_html(text: str) -> bool:
    """Telegram rejects the whole message on bad markup, so check before saving."""
    p = _Tags()
    p.feed(text)
    p.close()
    rest = text
    for t in _Tags.ALLOWED:
        rest = rest.replace(f"<{t}>", "").replace(f"</{t}>", "")
    return p.ok and not p.stack and "<" not in rest
