import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.fsm.storage.memory import MemoryStorage

import config
from database.db import init_db
from handlers.group import router as group_router
from handlers.shifts import private, router as public_router


async def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not config.BOT_TOKEN:
        logging.error("BOT_TOKEN не задан. Скопируйте .env.example в .env и вставьте токен CashACC.")
        return 1
    logging.info("CashACC, токен %s", config.masked_token())
    await init_db()
    bot = Bot(token=config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    try:
        try:
            me = await bot.get_me()
        except TelegramUnauthorizedError:
            logging.error("Telegram отклонил токен %s. Возьмите новый у @BotFather.", config.masked_token())
            await asyncio.sleep(30)
            return 1
        logging.info("CashACC запущен: @%s", me.username)
        dispatcher = Dispatcher(storage=MemoryStorage())
        dispatcher.include_router(group_router)
        dispatcher.include_router(private)
        dispatcher.include_router(public_router)
        await bot.delete_webhook(drop_pending_updates=False)
        await dispatcher.start_polling(bot)
        return 0
    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except (KeyboardInterrupt, SystemExit):
        raise
