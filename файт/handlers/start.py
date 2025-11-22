from aiogram import Router, types
from aiogram.filters import CommandStart

from database import get_or_create_user
from .menu import send_main_menu

router = Router()


@router.message(CommandStart())
async def cmd_start(message: types.Message) -> None:
    await get_or_create_user(
        tg_id=message.from_user.id,
        username=message.from_user.username,
    )

    await message.answer(
        "<b>Добро пожаловать в GTA RP бот!</b>\n"
        "Ты попал в текстовый город в стиле GTA 5 RP.\n"
        "Нажми кнопку ниже, чтобы открыть главное меню.",
    )

    await send_main_menu(message.chat.id, message.bot)
