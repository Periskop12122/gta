import random
import time

from aiogram import Router, F, types

from database import (
    get_db,
    get_or_create_user,
    get_or_create_character,
    get_or_create_jobs,
    get_or_create_crime,
    add_crime_actions,
)
from .menu import create_main_menu_keyboard

router = Router()


async def _get_all(user_obj: types.User):
    user = await get_or_create_user(user_obj.id, user_obj.username or user_obj.full_name)
    character = await get_or_create_character(
        user_id=user["id"],
        nickname=user_obj.username or user_obj.full_name,
    )
    jobs = await get_or_create_jobs(user["id"])
    crime = await get_or_create_crime(user["id"])
    return user, character, jobs, crime


def _jobs_main_keyboard() -> types.InlineKeyboardMarkup:
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="🚕 Таксист", callback_data="job_taxi_menu"),
                types.InlineKeyboardButton(text="📦 Грузчик", callback_data="job_loader_menu"),
            ],
            [
                types.InlineKeyboardButton(text="😈 Мафия", callback_data="job_mafia_menu"),
                types.InlineKeyboardButton(text="👮 Полиция", callback_data="job_police_menu"),
            ],
            [
                types.InlineKeyboardButton(text="⬅️ В меню", callback_data="jobs_back"),
            ],
        ],
    )


async def _build_jobs_main_text(character, crime) -> str:
    lines = [
        "<b>Работа</b>",
        f"Текущая работа: {character['job']}",
        "",
        f"Преступные действия: {crime['crime_actions']}",
        "",
        "Выбери направление работы:",
        "🚕 Таксист — вози игроков по вызовам.",
        "📦 Грузчик — таскай грузы на складе.",
        "😈 Мафия — криминальные задания.",
        "👮 Полиция — ловля преступников.",
    ]
    return "\n".join(lines)


@router.callback_query(F.data == "open_jobs")
async def callback_open_jobs(callback: types.CallbackQuery) -> None:
    _, character, _, crime = await _get_all(callback.from_user)
    text = await _build_jobs_main_text(character, crime)
    await callback.message.edit_text(text, reply_markup=_jobs_main_keyboard())
    await callback.answer()


@router.callback_query(F.data == "jobs_back")
async def callback_jobs_back(callback: types.CallbackQuery) -> None:
    await callback.message.edit_text(
        "Главное меню GTA RP:",
        reply_markup=create_main_menu_keyboard(),
    )
    await callback.answer()


# Здесь дальше можно развивать конкретную механику такси / грузчика / мафии / полиции,
# но уже сейчас есть базовое меню работы с учётом счётчика преступных действий.
