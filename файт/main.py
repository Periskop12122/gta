import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.client.default import DefaultBotProperties

from config import BOT_TOKEN
from database import init_db
from handlers import (
    start_router,
    menu_router,
    admin_router,
    casino_router,
    rewards_router,
    inventory_router,
    police_router,
    pvp_router,
    map_router,
    shops_router,
    market_router,
    trades_router,
    players_router,
)


async def main() -> None:
    logging.basicConfig(level=logging.INFO)

    if BOT_TOKEN == "REPLACE_ME_WITH_REAL_TOKEN":
        raise RuntimeError(
            "Укажи токен бота в переменной окружения BOT_TOKEN или напрямую в config.BOT_TOKEN",
        )

    await init_db()

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())

    dp.include_router(start_router)
    dp.include_router(menu_router)
    dp.include_router(admin_router)
    dp.include_router(casino_router)
    dp.include_router(rewards_router)
    dp.include_router(inventory_router)
    dp.include_router(police_router)
    dp.include_router(pvp_router)
    dp.include_router(map_router)
    dp.include_router(shops_router)
    dp.include_router(market_router)
    dp.include_router(trades_router)
    dp.include_router(players_router)

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
