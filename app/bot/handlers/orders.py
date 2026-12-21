import html
import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import texts
from app.bot.keyboards.menus import back_to_menu_kb
from app.bot.keyboards.orders import (admin_review_kb, order_view_kb, payment_kb)
from app.bot.notify import notify_admins, send_receipt_to_admins
from app.bot.utils import show
from app.core.config import get_settings
from app.core.money import format_toman
from app.db.enums import OrderStatus
from app.db.models import Order, User
from app.bot.delivery import deliver_config
from app.services import fulfillment
from app.services import orders as svc
from app.services.packages import get_active_package

router = Router()
log = logging.getLogger(__name__)
_DELIVERED = (OrderStatus.CONFIG_DELIVERED, OrderStatus.COMPLETED)


class ReceiptStates(StatesGroup):
    waiting = State()


async def _payment_page(cb: CallbackQuery, session: AsyncSession, order: Order) -> None:
    card = await svc.get_default_card(session)
    if card is None:
        await show(cb, texts.NO_PAYMENT_CARD, back_to_menu_kb())
        return
    text = texts.payment_page(order.public_id, order.volume_gb, order.price_toman,
                              card.bank_name, card.holder_name, card.card_number,
                              card.instructions, get_settings().order_expiry_hours)
    await show(cb, text, payment_kb(order, card.card_number))


@router.callback_query(F.data.regexp(r"^order:new:\d+$"))
async def create_order(cb: CallbackQuery, session: AsyncSession, user: User, bot: Bot) -> None:
    package = await get_active_package(session, int(cb.data.split(":")[2]))  # type: ignore
    if package is None:
        await cb.answer("این پکیج دیگر موجود نیست.", show_alert=True)
        return
    if await svc.get_default_card(session) is None:
        await cb.answer(texts.NO_PAYMENT_CARD, show_alert=True)
        return
    order, created = await svc.create_or_get_pending_order(
        session, user, package, get_settings().order_expiry_hours)
    if created:
        who = f"@{html.escape(user.username)}" if user.username else str(user.telegram_id)
        await notify_admins(bot, f"🆕 سفارش جدید <code>{order.public_id}</code>\n"
                                 f"👤 {who}\n📦 {order.volume_gb} گیگابایت — "
                                 f"{format_toman(order.price_toman)}")
    await _payment_page(cb, session, order)


@router.callback_query(F.data.regexp(r"^order:view:[A-Z0-9-]+$"))
async def view_order(cb: CallbackQuery, session: AsyncSession, user: User) -> None:
    order = await svc.get_order_for_user(session, user, cb.data.split(":", 2)[2])  # type: ignore
    if order is None:
        await cb.answer("سفارش پیدا نشد.", show_alert=True)
        return
    await svc.expire_if_needed(session, order)
    if order.status == OrderStatus.PENDING_PAYMENT:
        await _payment_page(cb, session, order)
        return
    await show(cb, texts.order_status_text(
        order.public_id, order.volume_gb, order.price_toman, order.status,
        order.manual_expiration_date, order.manual_remaining_traffic,
        order.manual_subscription_status),
        order_view_kb(order.public_id if order.status in _DELIVERED else None))


@router.callback_query(F.data.regexp(r"^order:config:[A-Z0-9-]+$"))
async def resend_config(cb: CallbackQuery, session: AsyncSession, user: User, bot: Bot) -> None:
    """Customers can re-fetch only their own, already delivered configuration."""
    order = await svc.get_order_for_user(session, user, cb.data.split(":", 2)[2])  # type: ignore
    config = (await fulfillment.get_latest_config(session, order.id)
              if order and order.status in _DELIVERED else None)
    if order is None or config is None:
        await cb.answer("سفارش پیدا نشد.", show_alert=True)
        return
    try:
        await deliver_config(bot, session, config.id, expected_telegram_id=user.telegram_id)
    except Exception as exc:  # type only: never log config content
        log.warning("config resend failed: %s", type(exc).__name__)
        await cb.answer(texts.CONFIG_RESEND_FAILED, show_alert=True)
        return
    await cb.answer(texts.CONFIG_RESENT, show_alert=True)


@router.callback_query(F.data.regexp(r"^order:cancel:[A-Z0-9-]+$"))
async def cancel_order(cb: CallbackQuery, session: AsyncSession, user: User) -> None:
    order = await svc.get_order_for_user(session, user, cb.data.split(":", 2)[2])  # type: ignore
    if order is None:
        await cb.answer("سفارش پیدا نشد.", show_alert=True)
        return
    try:
        await svc.cancel_order(session, order)
    except svc.InvalidState:
        await cb.answer(texts.CANNOT_CANCEL, show_alert=True)
        return
    await show(cb, texts.ORDER_CANCELLED, back_to_menu_kb())


@router.callback_query(F.data.regexp(r"^order:receipt:[A-Z0-9-]+$"))
async def ask_receipt(cb: CallbackQuery, session: AsyncSession, user: User,
                      state: FSMContext) -> None:
    public_id = cb.data.split(":", 2)[2]  # type: ignore
    order = await svc.get_order_for_user(session, user, public_id)
    if order is None or await svc.expire_if_needed(session, order) \
            or order.status != OrderStatus.PENDING_PAYMENT:
        await cb.answer(texts.ORDER_NOT_PAYABLE, show_alert=True)
        return
    await state.set_state(ReceiptStates.waiting)
    await state.update_data(public_id=public_id)
    await cb.answer()
    if isinstance(cb.message, Message):
        await cb.message.answer(texts.RECEIPT_PROMPT)


async def _handle_receipt(message: Message, session: AsyncSession, user: User,
                          state: FSMContext, bot: Bot, *, file_id: str,
                          unique_id: str, kind: str) -> None:
    data = await state.get_data()
    order = await svc.get_order_for_user(session, user, data.get("public_id", ""))
    if order is None:
        await state.clear()
        await message.answer(texts.ORDER_NOT_PAYABLE, reply_markup=back_to_menu_kb())
        return
    card = await svc.get_default_card(session)
    try:
        payment = await svc.submit_receipt(session, order, file_id=file_id,
                                           file_unique_id=unique_id, kind=kind,
                                           card_id=card.id if card else None)
    except svc.DuplicateReceipt:
        await message.answer(texts.RECEIPT_DUPLICATE)
        return
    except svc.InvalidState:
        await state.clear()
        await message.answer(texts.ORDER_NOT_PAYABLE, reply_markup=back_to_menu_kb())
        return
    await state.clear()
    await message.answer(texts.RECEIPT_RECEIVED, reply_markup=back_to_menu_kb())
    who = f"@{html.escape(user.username)}" if user.username else "—"
    caption = (f"🧾 رسید جدید — سفارش {order.public_id}\n"
               f"👤 {html.escape(user.first_name or '')} {who} (ID: {user.telegram_id})\n"
               f"📦 {order.volume_gb} گیگابایت\n💰 {format_toman(order.price_toman)}\n"
               "وضعیت: در انتظار بررسی مدیر")
    await send_receipt_to_admins(bot, kind, file_id, caption, admin_review_kb(payment.id))


@router.message(ReceiptStates.waiting, F.photo)
async def receipt_photo(message: Message, session: AsyncSession, user: User,
                        state: FSMContext, bot: Bot) -> None:
    photo = message.photo[-1]  # type: ignore[index]
    await _handle_receipt(message, session, user, state, bot, file_id=photo.file_id,
                          unique_id=photo.file_unique_id, kind="photo")


@router.message(ReceiptStates.waiting, F.document)
async def receipt_document(message: Message, session: AsyncSession, user: User,
                           state: FSMContext, bot: Bot) -> None:
    doc = message.document
    mime = (doc.mime_type or "")  # type: ignore[union-attr]
    if not (mime.startswith("image/") or mime == "application/pdf"):
        await message.answer(texts.RECEIPT_WRONG_TYPE)
        return
    await _handle_receipt(message, session, user, state, bot, file_id=doc.file_id,  # type: ignore
                          unique_id=doc.file_unique_id, kind="document")  # type: ignore


@router.message(ReceiptStates.waiting)
async def receipt_wrong_content(message: Message) -> None:
    await message.answer(texts.RECEIPT_WRONG_TYPE)
