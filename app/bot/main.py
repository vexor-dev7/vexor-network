import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from app.bot.handlers import admin, orders, purchase, start
from app.bot.middlewares import DbSessionMiddleware, UserMiddleware
from app.bot.worker import outbox_loop
from app.core.config import get_settings
from app.db.base import SessionLocal
from app.db.seed import seed_packages


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.update.middleware(DbSessionMiddleware(SessionLocal))
    dp.message.middleware(UserMiddleware())
    dp.callback_query.middleware(UserMiddleware())
    dp.include_router(admin.router)
    dp.include_router(start.router)
    dp.include_router(purchase.router)
    dp.include_router(orders.router)
    return dp


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    if not settings.bot_token or "PLACEHOLDER" in settings.bot_token:
        raise SystemExit("BOT_TOKEN is not set. Fill it in your .env file.")
    await seed_packages()
    bot = Bot(settings.bot_token,
              default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    worker = asyncio.create_task(outbox_loop(bot, SessionLocal))
    try:
        await build_dispatcher().start_polling(bot)
    finally:
        worker.cancel()


if __name__ == "__main__":
    asyncio.run(main())
