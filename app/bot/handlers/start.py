from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import texts
from app.bot.keyboards.menus import back_to_menu_kb, main_menu_kb, support_kb
from app.bot.keyboards.orders import my_orders_kb
from app.bot.utils import show
from app.core.config import get_settings
from app.services import settings as bot_settings
from app.db.enums import FeedbackStatus
from app.db.models import Feedback, Order, User

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(texts.WELCOME,
                         reply_markup=main_menu_kb(get_settings().official_channel_url))


@router.callback_query(F.data == "menu:main")
async def back_to_main(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show(cb, texts.WELCOME, main_menu_kb(get_settings().official_channel_url))


@router.callback_query(F.data == "menu:guide")
async def guide(cb: CallbackQuery) -> None:
    await show(cb, texts.GUIDE, back_to_menu_kb())


@router.callback_query(F.data == "menu:support")
async def support(cb: CallbackQuery) -> None:
    username = bot_settings.current["support_username"].lstrip("@")
    await show(cb, texts.support_text(username), support_kb(username))


@router.callback_query(F.data == "menu:channel")
async def channel_missing(cb: CallbackQuery) -> None:
    # Only reachable when no valid channel URL is configured.
    await show(cb, texts.channel_not_set(), back_to_menu_kb())


@router.callback_query(F.data == "menu:orders")
async def my_orders(cb: CallbackQuery, session: AsyncSession, user: User) -> None:
    res = await session.execute(
        select(Order).where(Order.user_id == user.id)
        .order_by(Order.created_at.desc()).limit(10))
    orders = list(res.scalars())
    if not orders:
        await show(cb, texts.my_orders_empty(), back_to_menu_kb())
        return
    lines = ["📦 <b>سفارش‌های شما</b>\n"]
    for o in orders:
        lines.append(f"• <code>{o.public_id}</code> — {o.volume_gb} گیگابایت — "
                     f"{texts.STATUS_FA[o.status]}")
    await show(cb, "\n".join(lines), my_orders_kb(orders))


@router.callback_query(F.data == "menu:testimonials")
async def testimonials(cb: CallbackQuery, session: AsyncSession) -> None:
    """Only moderator-approved reviews with publication permission; no names shown."""
    res = await session.execute(
        select(Feedback).where(Feedback.status == FeedbackStatus.APPROVED,
                               Feedback.publish_permission.is_(True))
        .order_by(Feedback.created_at.desc()).limit(5))
    items = list(res.scalars())
    if not items:
        await show(cb, texts.testimonials_empty(), back_to_menu_kb())
        return
    lines = ["💚 <b>رضایت مشتریان</b>\n"]
    for f in items:
        body = f.edited_text or f.text or ""
        lines.append("⭐" * f.rating + (f"\n{body}" if body else "") + "\n")
    await show(cb, "\n".join(lines), back_to_menu_kb())
