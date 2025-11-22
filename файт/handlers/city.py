import random
import time

from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from database import get_db, get_or_create_user, get_or_create_character
from .menu import create_main_menu_keyboard

router = Router()


def create_city_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="💼 Работа", callback_data="city_work"),
            InlineKeyboardButton(text="💣 Криминал", callback_data="city_crime"),
        ],
        [
            InlineKeyboardButton(text="🎰 Казино", callback_data="city_casino"),
        ],
        [
            InlineKeyboardButton(text="⬅️ В меню", callback_data="city_back"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def _format_cd(seconds_left: int) -> str:
    if seconds_left <= 0:
        return "готово"
    mins, secs = divmod(seconds_left, 60)
    if mins:
        return f"{mins} мин {secs} с"
    return f"{secs} с"


async def _get_character(from_user: types.User) -> tuple:
    user = await get_or_create_user(from_user.id, from_user.username or from_user.full_name)
    character = await get_or_create_character(
        user_id=user["id"],
        nickname=from_user.username or from_user.full_name,
    )
    return user, character


async def _build_city_text(character) -> str:
    now_ts = int(time.time())
    work_cd = max(0, 60 - (now_ts - int(character["last_work_ts"])))
    crime_cd = max(0, 120 - (now_ts - int(character["last_crime_ts"])))
    casino_cd = max(0, 30 - (now_ts - int(character["last_casino_ts"])))

    jail_left = max(0, int(character["jail_until"]) - now_ts)
    in_jail = jail_left > 0

    lines = [
        "<b>Город</b>",
        f"Локация: {character['location']}",
        f"Работа: {character['job']}",
        "",
        f"Наличные: ${character['cash']} | Банк: ${character['bank']}",
        f"Уровень розыска: {character['wanted_level']}",
        f"Выносливость: {character['stamina']}",
        "",
        f"Работа: {_format_cd(work_cd)}",
        f"Криминал: {_format_cd(crime_cd)}",
        f"Казино: {_format_cd(casino_cd)}",
    ]

    if in_jail:
        lines.append("")
        lines.append(f"🚔 Ты в тюрьме ещё {_format_cd(jail_left)}")

    return "\n".join(lines)


async def _grant_exp(user_id: int, character, amount: int):
    if amount <= 0:
        return character

    level = int(character["level"])
    exp = int(character["exp"]) + int(amount)

    # простая формула: для каждого уровня нужно level * 100 опыта
    while True:
        need = max(100, level * 100)
        if exp < need:
            break
        exp -= need
        level += 1

    db = await get_db()
    await db.execute(
        "UPDATE characters SET level = ?, exp = ? WHERE user_id = ?",
        (level, exp, user_id),
    )
    await db.commit()

    cursor = await db.execute("SELECT * FROM characters WHERE user_id = ?", (user_id,))
    return await cursor.fetchone()


@router.message(Command("city"))
async def cmd_city(message: types.Message) -> None:
    _, character = await _get_character(message.from_user)
    text = await _build_city_text(character)
    await message.answer(text, reply_markup=create_city_keyboard())


@router.callback_query(F.data == "open_city")
async def callback_open_city(callback: types.CallbackQuery) -> None:
    _, character = await _get_character(callback.from_user)
    text = await _build_city_text(character)
    await callback.message.edit_text(text, reply_markup=create_city_keyboard())
    await callback.answer()


@router.callback_query(F.data == "city_back")
async def callback_city_back(callback: types.CallbackQuery) -> None:
    await callback.message.edit_text(
        "Главное меню GTA RP:",
        reply_markup=create_main_menu_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "city_work")
async def callback_city_work(callback: types.CallbackQuery) -> None:
    user, character = await _get_character(callback.from_user)
    now_ts = int(time.time())

    if int(character["jail_until"]) > now_ts:
        jail_left = int(character["jail_until"]) - now_ts
        await callback.answer(f"Ты в тюрьме ещё {_format_cd(jail_left)}", show_alert=True)
        return

    last_ts = int(character["last_work_ts"])
    cd = 60
    if now_ts - last_ts < cd:
        await callback.answer(
            f"Слишком рано. До следующей работы: {_format_cd(cd - (now_ts - last_ts))}",
            show_alert=True,
        )
        return

    salary = random.randint(150, 350)

    db = await get_db()
    await db.execute(
        "UPDATE characters SET cash = cash + ?, last_work_ts = ? WHERE user_id = ?",
        (salary, now_ts, user["id"]),
    )
    await db.commit()

    # выдать опыт за работу
    character = await _grant_exp(user["id"], character, amount=50)

    text = await _build_city_text(character)
    text += f"\n\n💼 Ты отработал смену и получил ${salary}"

    await callback.message.edit_text(text, reply_markup=create_city_keyboard())
    await callback.answer()


@router.callback_query(F.data == "city_crime")
async def callback_city_crime(callback: types.CallbackQuery) -> None:
    user, character = await _get_character(callback.from_user)
    now_ts = int(time.time())

    if int(character["jail_until"]) > now_ts:
        jail_left = int(character["jail_until"]) - now_ts
        await callback.answer(f"Ты в тюрьме ещё {_format_cd(jail_left)}", show_alert=True)
        return

    last_ts = int(character["last_crime_ts"])
    cd = 120
    if now_ts - last_ts < cd:
        await callback.answer(
            f"Слишком рано. До следующего дела: {_format_cd(cd - (now_ts - last_ts))}",
            show_alert=True,
        )
        return

    db = await get_db()

    success_chance = 0.6
    if random.random() < success_chance:
        profit = random.randint(400, 900)
        await db.execute(
            "UPDATE characters SET cash = cash + ?, last_crime_ts = ?, wanted_level = wanted_level + 1 WHERE user_id = ?",
            (profit, now_ts, user["id"]),
        )
        await db.commit()

        # успешное преступление даёт больше опыта
        character = await _grant_exp(user["id"], character, amount=120)

        text = await _build_city_text(character)
        text += f"\n\n💣 Ограбление удалось! Ты получил ${profit}, но уровень розыска вырос."
    else:
        jail_duration = 300
        await db.execute(
            "UPDATE characters SET last_crime_ts = ?, jail_until = ?, wanted_level = 0 WHERE user_id = ?",
            (now_ts, now_ts + jail_duration, user["id"]),
        )
        await db.commit()

        # неудача тоже даёт немного опыта
        character = await _grant_exp(user["id"], character, amount=40)

        text = await _build_city_text(character)
        text += "\n\n🚔 Тебя поймали. Ты отправлен в тюрьму на 5 минут. Уровень розыска сброшен."

    await callback.message.edit_text(text, reply_markup=create_city_keyboard())
    await callback.answer()


@router.callback_query(F.data == "city_casino")
async def callback_city_casino(callback: types.CallbackQuery) -> None:
    user, character = await _get_character(callback.from_user)
    now_ts = int(time.time())

    if int(character["jail_until"]) > now_ts:
        jail_left = int(character["jail_until"]) - now_ts
        await callback.answer(f"Ты в тюрьме ещё {_format_cd(jail_left)}", show_alert=True)
        return

    last_ts = int(character["last_casino_ts"])
    cd = 30
    if now_ts - last_ts < cd:
        await callback.answer(
            f"Слишком рано. До следующей ставки: {_format_cd(cd - (now_ts - last_ts))}",
            show_alert=True,
        )
        return

    bet = 200
    if character["cash"] < bet:
        await callback.answer("Недостаточно наличных для ставки ($200)", show_alert=True)
        return

    db = await get_db()

    if random.random() < 0.5:
        # проигрыш
        change = -bet
        result_text = "🎰 Ты проиграл $200. Казино всегда в плюсе."
    else:
        # выигрыш
        change = bet
        result_text = "🎰 Удача на твоей стороне! Ты выиграл $200."

    await db.execute(
        "UPDATE characters SET cash = cash + ?, last_casino_ts = ? WHERE user_id = ?",
        (change, now_ts, user["id"]),
    )
    await db.commit()

    cursor = await db.execute("SELECT * FROM characters WHERE user_id = ?", (user["id"],))
    character = await cursor.fetchone()

    text = await _build_city_text(character)
    text += "\n\n" + result_text

    await callback.message.edit_text(text, reply_markup=create_city_keyboard())
    await callback.answer()
