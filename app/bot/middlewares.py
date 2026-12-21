from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message

from app.services import settings as bot_settings
from app.services.users import get_or_create_user


class DbSessionMiddleware(BaseMiddleware):
    """Opens one DB session per update and passes it to handlers as `session`."""

    def __init__(self, sessionmaker):
        self.sessionmaker = sessionmaker

    async def __call__(self, handler, event, data):
        async with self.sessionmaker() as session:
            data["session"] = session
            await bot_settings.refresh(session)
            return await handler(event, data)


class UserMiddleware(BaseMiddleware):
    """Auto-registers the Telegram user and blocks users flagged as blocked."""

    async def __call__(self, handler, event, data):
        tg_user = data.get("event_from_user")
        if tg_user is None or tg_user.is_bot:
            return await handler(event, data)
        user = await get_or_create_user(data["session"], tg_user)
        if user.is_blocked:
            text = "دسترسی شما به این ربات محدود شده است."
            if isinstance(event, CallbackQuery):
                await event.answer(text, show_alert=True)
            elif isinstance(event, Message):
                await event.answer(text)
            return None
        data["user"] = user
        return await handler(event, data)
