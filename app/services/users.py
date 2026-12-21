"""User registration. Only Telegram-provided data is stored (no extra personal info)."""
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User


async def _by_telegram_id(session: AsyncSession, telegram_id: int) -> User | None:
    res = await session.execute(select(User).where(User.telegram_id == telegram_id))
    return res.scalar_one_or_none()


async def get_or_create_user(session: AsyncSession, tg_user) -> User:
    """Return the user row for a Telegram user, creating/updating it as needed."""
    user = await _by_telegram_id(session, tg_user.id)
    if user is None:
        user = User(telegram_id=tg_user.id, username=tg_user.username,
                    first_name=tg_user.first_name)
        session.add(user)
        try:
            await session.commit()
        except IntegrityError:
            # two simultaneous /start from the same user: the other one won the race
            await session.rollback()
            user = await _by_telegram_id(session, tg_user.id)
            assert user is not None
        return user
    if user.username != tg_user.username or user.first_name != tg_user.first_name:
        user.username = tg_user.username
        user.first_name = tg_user.first_name
        await session.commit()
    return user
