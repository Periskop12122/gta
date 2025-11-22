import time
import random

from aiogram import Router, F, types

from database import get_db, get_or_create_user, get_or_create_character, get_or_create_progress
from .menu import create_main_menu_keyboard

router = Router()


DAILY_COOLDOWN = 24 * 60 * 60


def _format_cd(seconds_left: int) -> str:
    if seconds_left <= 0:
        return "готово"
    mins, secs = divmod(seconds_left, 60)
    hours, mins = divmod(mins, 60)
    parts = []
    if hours:
        parts.append(f"{hours} ч")
    if mins:
        parts.append(f"{mins} мин")
    if not parts:
        parts.append(f"{secs} с")
    return " ".join(parts)


async def _get_all(from_user: types.User):
    user = await get_or_create_user(from_user.id, from_user.username or from_user.full_name)
    character = await get_or_create_character(
        user_id=user["id"],
        nickname=from_user.username or from_user.full_name,
    )
    progress = await get_or_create_progress(user["id"])
    return user, character, progress


async def _build_rewards_text(character, progress) -> str:
    now_ts = int(time.time())

    daily_left = max(0, int(progress["last_daily_ts"]) + DAILY_COOLDOWN - now_ts)

    level = int(character["level"])
    available_level_case_level = (level // 5) * 5
    if available_level_case_level < 5:
        available_level_case_level = 0
    last_case_level = int(progress["last_level_case_level"])
    has_level_case = available_level_case_level > last_case_level

    lines = [
        "<b>Награды</b>",
        f"Текущий уровень: {level}",
        "",
        "🧰 Платный кейс:",
        "Доступен с 1 уровня. Стоимость открытия: $1000.",
        "",
        "🎁 Ежедневный бонус:",
        f"Статус: {'доступен' if daily_left == 0 else 'через ' + _format_cd(daily_left)}",
        "",
        "🗃 Кейс за уровни (каждые 5 уровней, бесплатно):",
    ]

    if available_level_case_level == 0:
        lines.append("Кейсы откроются с 5 уровня.")
    else:
        if has_level_case:
            lines.append(
                f"Доступен кейс за {available_level_case_level} уровень(ь).",
            )
        else:
            lines.append("Все текущие кейсы уже открыты.")

    return "\n".join(lines)


@router.callback_query(F.data == "open_rewards")
async def callback_open_rewards(callback: types.CallbackQuery) -> None:
    _, character, progress = await _get_all(callback.from_user)
    text = await _build_rewards_text(character, progress)

    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="🕒 Ежедневный бонус", callback_data="reward_daily"),
            ],
            [
                types.InlineKeyboardButton(text="🗃 Бесплатный кейс (уровни)", callback_data="reward_level_case"),
            ],
            [
                types.InlineKeyboardButton(text="🧰 Платный кейс ($1000)", callback_data="reward_paid_case"),
            ],
            [
                types.InlineKeyboardButton(text="⬅️ В меню", callback_data="rewards_back"),
            ],
        ],
    )

    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "reward_paid_case")
async def callback_reward_paid_case(callback: types.CallbackQuery) -> None:
    user, character, progress = await _get_all(callback.from_user)

    level = int(character["level"])
    if level < 1:
        await callback.answer("Кейс доступен с 1 уровня.", show_alert=True)
        return

    cost = 1000
    if int(character["cash"]) < cost:
        await callback.answer("Недостаточно наличных для открытия кейса ($1000).", show_alert=True)
        return

    db = await get_db()

    # списываем стоимость
    await db.execute(
        "UPDATE characters SET cash = cash - ? WHERE user_id = ?",
        (cost, user["id"]),
    )

    # базовая награда денег из кейса
    money_reward = 500 + level * 80 + random.randint(0, 700)

    await db.execute(
        "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
        (money_reward, user["id"]),
    )

    # шанс получить предмет (чуть выше, чем у бесплатного кейса)
    item_row = None
    if random.random() < 0.85:
        cursor = await db.execute(
            "SELECT id, name FROM items ORDER BY RANDOM() LIMIT 1",
        )
        item_row = await cursor.fetchone()
        if item_row:
            await db.execute(
                "INSERT INTO user_items (user_id, item_id) VALUES (?, ?)",
                (user["id"], item_row["id"]),
            )

    await db.commit()

    cursor = await db.execute("SELECT * FROM characters WHERE user_id = ?", (user["id"],))
    character = await cursor.fetchone()
    progress = await get_or_create_progress(user["id"])

    text = await _build_rewards_text(character, progress)
    text += f"\n\nТы открыл платный кейс и получил <b>${money_reward}</b>."

    if item_row:
        text += f"\nДополнительно: предмет <b>{item_row['name']}</b> (см. в инвентаре)."

    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="🕒 Ежедневный бонус", callback_data="reward_daily"),
            ],
            [
                types.InlineKeyboardButton(text="🗃 Бесплатный кейс (уровни)", callback_data="reward_level_case"),
            ],
            [
                types.InlineKeyboardButton(text="🧰 Платный кейс ($1000)", callback_data="reward_paid_case"),
            ],
            [
                types.InlineKeyboardButton(text="⬅️ В меню", callback_data="rewards_back"),
            ],
        ],
    )

    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "rewards_back")
async def callback_rewards_back(callback: types.CallbackQuery) -> None:
    await callback.message.edit_text(
        "Главное меню GTA RP:",
        reply_markup=create_main_menu_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "reward_daily")
async def callback_reward_daily(callback: types.CallbackQuery) -> None:
    user, character, progress = await _get_all(callback.from_user)
    now_ts = int(time.time())

    last_daily = int(progress["last_daily_ts"])
    if now_ts - last_daily < DAILY_COOLDOWN:
        left = DAILY_COOLDOWN - (now_ts - last_daily)
        await callback.answer(f"Бонус будет доступен через {_format_cd(left)}", show_alert=True)
        return

    level = int(character["level"])
    base = 500
    extra = level * 50
    bonus = base + extra + random.randint(0, 200)

    db = await get_db()
    await db.execute(
        "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
        (bonus, user["id"]),
    )
    await db.execute(
        "UPDATE user_progress SET last_daily_ts = ? WHERE user_id = ?",
        (now_ts, user["id"]),
    )
    await db.commit()

    cursor = await db.execute("SELECT * FROM characters WHERE user_id = ?", (user["id"],))
    character = await cursor.fetchone()
    progress = await get_or_create_progress(user["id"])

    text = await _build_rewards_text(character, progress)
    text += f"\n\nТы получил ежедневный бонус: <b>${bonus}</b>."

    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="🕒 Ежедневный бонус", callback_data="reward_daily"),
            ],
            [
                types.InlineKeyboardButton(text="🗃 Бесплатный кейс (уровни)", callback_data="reward_level_case"),
            ],
            [
                types.InlineKeyboardButton(text="🧰 Платный кейс ($1000)", callback_data="reward_paid_case"),
            ],
            [
                types.InlineKeyboardButton(text="⬅️ В меню", callback_data="rewards_back"),
            ],
        ],
    )

    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "reward_level_case")
async def callback_reward_level_case(callback: types.CallbackQuery) -> None:
    user, character, progress = await _get_all(callback.from_user)
    now_ts = int(time.time())  # оставлено на будущее, если понадобится

    level = int(character["level"])
    available_level_case_level = (level // 5) * 5
    if available_level_case_level < 5:
        await callback.answer("Кейсы доступны только с 5 уровня.", show_alert=True)
        return

    last_case_level = int(progress["last_level_case_level"])
    if available_level_case_level <= last_case_level:
        await callback.answer("Нет доступных кейсов. Прокачай уровень.", show_alert=True)
        return

    db = await get_db()

    # базовая награда денег
    money_reward = 1000 + level * 100 + random.randint(0, 500)

    await db.execute(
        "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
        (money_reward, user["id"]),
    )

    # шанс получить предмет из таблицы items
    item_row = None
    if random.random() < 0.7:
        cursor = await db.execute(
            "SELECT id, name FROM items ORDER BY RANDOM() LIMIT 1",
        )
        item_row = await cursor.fetchone()
        if item_row:
            await db.execute(
                "INSERT INTO user_items (user_id, item_id) VALUES (?, ?)",
                (user["id"], item_row["id"]),
            )

    await db.execute(
        "UPDATE user_progress SET last_level_case_level = ? WHERE user_id = ?",
        (available_level_case_level, user["id"]),
    )

    await db.commit()

    cursor = await db.execute("SELECT * FROM characters WHERE user_id = ?", (user["id"],))
    character = await cursor.fetchone()
    progress = await get_or_create_progress(user["id"])

    text = await _build_rewards_text(character, progress)

    text += f"\n\nТы открыл кейс за {available_level_case_level} уровень и получил <b>${money_reward}</b>."

    if item_row:
        text += f"\nДополнительно: предмет <b>{item_row['name']}</b> (см. в инвентаре)."

    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="🕒 Ежедневный бонус", callback_data="reward_daily"),
            ],
            [
                types.InlineKeyboardButton(text="🗃 Бесплатный кейс (уровни)", callback_data="reward_level_case"),
            ],
            [
                types.InlineKeyboardButton(text="🧰 Платный кейс ($1000)", callback_data="reward_paid_case"),
            ],
            [
                types.InlineKeyboardButton(text="⬅️ В меню", callback_data="rewards_back"),
            ],
        ],
    )

    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()
