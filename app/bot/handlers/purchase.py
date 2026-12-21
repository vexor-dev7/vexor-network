from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import texts
from app.bot.keyboards.menus import back_to_menu_kb, packages_kb
from app.bot.keyboards.orders import confirm_order_kb
from app.bot.utils import show
from app.services.packages import get_active_package, list_active_packages

router = Router()


@router.callback_query(F.data == "menu:buy")
async def choose_package(cb: CallbackQuery, session: AsyncSession) -> None:
    packages = await list_active_packages(session)
    if not packages:
        await show(cb, texts.no_packages(), back_to_menu_kb())
        return
    await show(cb, texts.packages_title(), packages_kb(packages))


@router.callback_query(F.data.regexp(r"^pkg:\d+$"))
async def package_selected(cb: CallbackQuery, session: AsyncSession) -> None:
    package_id = int(cb.data.split(":")[1])  # type: ignore[union-attr]
    package = await get_active_package(session, package_id)
    if package is None:  # deactivated/removed while the customer had the list open
        await cb.answer("این پکیج دیگر موجود نیست.", show_alert=True)
        return
    await show(cb, texts.package_summary(package.volume_gb, package.price_toman,
                                         package.description), confirm_order_kb(package.id))
