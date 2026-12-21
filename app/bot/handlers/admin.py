"""Telegram-side admin actions. Only IDs listed in ADMIN_TELEGRAM_IDS can use them."""
import html

from aiogram import Bot, F, Router
from aiogram.filters import BaseFilter, Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.orders import retry_receipt_kb
from app.bot.notify import notify_admins, notify_user
from app.core.config import get_settings
from app.core.money import format_toman
from app.core.text import parse_card_number
from app.db.models import PaymentCard, User
from app.services import orders as svc


class IsAdmin(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        return event.from_user is not None and event.from_user.id in get_settings().admin_ids


router = Router()
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


class RejectStates(StatesGroup):
    reason = State()


@router.callback_query(F.data.regexp(r"^pay:ok:\d+$"))
async def approve(cb: CallbackQuery, session: AsyncSession, bot: Bot) -> None:
    payment_id = int(cb.data.split(":")[2])  # type: ignore[union-attr]
    try:
        payment, order = await svc.approve_payment(session, payment_id, cb.from_user.id)
    except svc.InvalidState:
        await cb.answer("این پرداخت قبلاً بررسی شده است.", show_alert=True)
        return
    if isinstance(cb.message, Message):
        await cb.message.edit_reply_markup(reply_markup=None)
    await cb.answer("✅ تأیید شد")
    customer = await session.get(User, order.user_id)
    if customer:
        await notify_user(bot, customer.telegram_id,
                          f"✅ پرداخت سفارش <code>{order.public_id}</code> تأیید شد.\n"
                          "سرویس شما در حال تهیه است و به‌محض آماده شدن در همین ربات ارسال می‌شود.")
    await notify_admins(bot, f"🛠 سفارش <code>{order.public_id}</code> نیاز به تهیه کانفیگ دارد.\n"
                             f"📦 {order.volume_gb} گیگابایت — {format_toman(order.price_toman)}")


@router.callback_query(F.data.regexp(r"^pay:no:\d+$"))
async def ask_reject_reason(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(RejectStates.reason)
    await state.update_data(payment_id=int(cb.data.split(":")[2]))  # type: ignore[union-attr]
    await cb.answer()
    if isinstance(cb.message, Message):
        await cb.message.answer("دلیل رد پرداخت را بنویسید (برای انصراف: /cancel):")


@router.message(RejectStates.reason, Command("cancel"))
async def cancel_reject(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("انصراف داده شد. دکمه‌های رسید همچنان فعال هستند.")


@router.message(RejectStates.reason, F.text)
async def do_reject(message: Message, session: AsyncSession, state: FSMContext,
                    bot: Bot) -> None:
    data = await state.get_data()
    reason = (message.text or "").strip()[:500]
    if not reason:
        await message.answer("لطفاً دلیل را به‌صورت متن بنویسید.")
        return
    try:
        _, order = await svc.reject_payment(session, data["payment_id"], message.from_user.id,  # type: ignore
                                            reason, get_settings().order_expiry_hours)
    except svc.InvalidState:
        await state.clear()
        await message.answer("این پرداخت قبلاً بررسی شده است.")
        return
    await state.clear()
    await message.answer(f"❌ پرداخت سفارش {order.public_id} رد شد و به مشتری اطلاع داده شد.")
    customer = await session.get(User, order.user_id)
    if customer:
        await notify_user(bot, customer.telegram_id,
                          f"❌ پرداخت سفارش <code>{order.public_id}</code> تأیید نشد.\n"
                          f"دلیل: {html.escape(reason)}\n\n"
                          "در صورت واریز صحیح، می‌توانید رسید جدید ارسال کنید.",
                          reply_markup=retry_receipt_kb(order.public_id))


# ---- bank card management (the web panel will replace these in Stage 4) ----

@router.message(Command("addcard"))
async def add_card(message: Message, command: CommandObject, session: AsyncSession) -> None:
    parts = [p.strip() for p in (command.args or "").split("|")]
    number = parse_card_number(parts[2]) if len(parts) == 3 else None
    if len(parts) != 3 or not parts[0] or not parts[1] or number is None:
        await message.answer(
            "فرمت:\n<code>/addcard نام بانک | نام صاحب کارت | شماره کارت ۱۶ رقمی</code>")
        return
    has_default = (await session.execute(
        select(PaymentCard.id).where(PaymentCard.is_default.is_(True)))).first() is not None
    card = PaymentCard(bank_name=parts[0], holder_name=parts[1], card_number=number,
                       is_default=not has_default)
    session.add(card)
    await session.commit()
    await message.answer(f"✅ کارت با شناسه {card.id} اضافه شد."
                         + ("" if has_default else " (به‌عنوان کارت پیش‌فرض)"))


@router.message(Command("cards"))
async def list_cards(message: Message, session: AsyncSession) -> None:
    cards = (await session.execute(select(PaymentCard).order_by(PaymentCard.id))).scalars().all()
    if not cards:
        await message.answer("هنوز کارتی ثبت نشده. از /addcard استفاده کنید.")
        return
    lines = [f"{c.id} — {html.escape(c.bank_name)} — {html.escape(c.holder_name)} — "
             f"<code>{c.card_number}</code>" + (" ⭐ پیش‌فرض" if c.is_default else "")
             + ("" if c.is_active else " (غیرفعال)") for c in cards]
    await message.answer("\n".join(lines))


@router.message(Command("setcard"))
async def set_default_card(message: Message, command: CommandObject,
                           session: AsyncSession) -> None:
    arg = (command.args or "").strip()
    card = await session.get(PaymentCard, int(arg)) if arg.isdigit() else None
    if card is None or not card.is_active:
        await message.answer("فرمت: <code>/setcard شناسه_کارت</code> (کارت باید فعال باشد)")
        return
    await session.execute(update(PaymentCard).values(is_default=False))
    card.is_default = True
    await session.commit()
    await message.answer(f"⭐ کارت {card.id} به‌عنوان پیش‌فرض تنظیم شد.")
