import random
import time

from aiogram import Router, F, types

from database import get_db, get_or_create_user, get_or_create_character
from .menu import create_main_menu_keyboard

router = Router()


BET_DEFAULT = 200


def create_casino_keyboard() -> types.InlineKeyboardMarkup:
    buttons = [
        [
            types.InlineKeyboardButton(text="🃏 Блэкджек", callback_data="casino_blackjack"),
        ],
        [
            types.InlineKeyboardButton(text="🎯 Рулетка", callback_data="casino_roulette_menu"),
        ],
        [
            types.InlineKeyboardButton(text="🎰 Слоты", callback_data="casino_slots"),
        ],
        [
            types.InlineKeyboardButton(text="⬅️ В меню", callback_data="casino_back"),
        ],
    ]
    return types.InlineKeyboardMarkup(inline_keyboard=buttons)


def create_roulette_keyboard() -> types.InlineKeyboardMarkup:
    buttons = [
        [
            types.InlineKeyboardButton(text="🔴 Красное", callback_data="casino_roulette_red"),
            types.InlineKeyboardButton(text="⚫ Чёрное", callback_data="casino_roulette_black"),
        ],
        [
            types.InlineKeyboardButton(text="🟢 Зеро", callback_data="casino_roulette_green"),
        ],
        [
            types.InlineKeyboardButton(text="⬅️ Назад", callback_data="open_casino"),
        ],
    ]
    return types.InlineKeyboardMarkup(inline_keyboard=buttons)


async def _get_character(from_user: types.User):
    user = await get_or_create_user(from_user.id, from_user.username or from_user.full_name)
    character = await get_or_create_character(
        user_id=user["id"],
        nickname=from_user.username or from_user.full_name,
    )
    return user, character


async def _check_jail(character) -> int:
    now_ts = int(time.time())
    jail_left = max(0, int(character["jail_until"]) - now_ts)
    return jail_left


async def _build_casino_text(character) -> str:
    lines = [
        "<b>Казино</b>",
        f"Наличные: ${character['cash']} | Банк: ${character['bank']}",
        "Ставка по умолчанию: $" + str(BET_DEFAULT),
        "",
        "Игры:",
        "🃏 Блэкджек — быстрый раунд, без сложных правил.",
        "🎯 Рулетка — красное/чёрное/зеро.",
        "🎰 Слоты — три барабана с символами.",
    ]
    return "\n".join(lines)


@router.callback_query(F.data == "open_casino")
async def callback_open_casino(callback: types.CallbackQuery) -> None:
    user, character = await _get_character(callback.from_user)
    if character["location"] != "Казино":
        await callback.answer(
            "Ты сейчас не в казино. Сначала доберись до казино через карту.",
            show_alert=True,
        )
        return

    text = await _build_casino_text(character)
    await callback.message.edit_text(text, reply_markup=create_casino_keyboard())
    await callback.answer()


@router.callback_query(F.data == "casino_back")
async def callback_casino_back(callback: types.CallbackQuery) -> None:
    await callback.message.edit_text(
        "Главное меню GTA RP:",
        reply_markup=create_main_menu_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "casino_blackjack")
async def callback_casino_blackjack(callback: types.CallbackQuery) -> None:
    user, character = await _get_character(callback.from_user)
    jail_left = await _check_jail(character)
    if jail_left > 0:
        await callback.answer(f"Ты в тюрьме ещё {jail_left // 60} мин.", show_alert=True)
        return

    if character["cash"] < BET_DEFAULT:
        await callback.answer("Недостаточно денег для ставки.", show_alert=True)
        return

    # упрощённый блэкджек: считаем итоговые суммы игрока и дилера
    player_total = random.randint(12, 21)
    dealer_total = random.randint(15, 23)

    db = await get_db()

    if player_total > 21:
        delta = -BET_DEFAULT
        result = "ПЕРЕБОР! Ты проиграл."
    elif dealer_total > 21 or player_total > dealer_total:
        delta = BET_DEFAULT
        result = "Ты победил дилера!"
    elif player_total == dealer_total:
        delta = 0
        result = "Ничья. Ставка возвращена."
    else:
        delta = -BET_DEFAULT
        result = "Дилер оказался сильнее. Ты проиграл."

    if delta != 0:
        await db.execute(
            "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
            (delta, user["id"]),
        )
        await db.commit()

    cursor = await db.execute("SELECT * FROM characters WHERE user_id = ?", (user["id"],))
    character = await cursor.fetchone()

    text = (
        "<b>Блэкджек</b>\n"
        f"Твои очки: {player_total}\n"
        f"Очки дилера: {dealer_total}\n\n"
        f"{result}\n\n"
        f"Твой баланс: ${character['cash']}"
    )

    await callback.message.edit_text(text, reply_markup=create_casino_keyboard())
    await callback.answer()


@router.callback_query(F.data == "casino_roulette_menu")
async def callback_casino_roulette_menu(callback: types.CallbackQuery) -> None:
    _, character = await _get_character(callback.from_user)
    text = (
        "<b>Рулетка</b>\n"
        f"Баланс: ${character['cash']}\n"
        f"Ставка: ${BET_DEFAULT}\n\n"
        "Сделай ставку на цвет."
    )
    await callback.message.edit_text(text, reply_markup=create_roulette_keyboard())
    await callback.answer()


async def _roulette_spin(color: str, callback: types.CallbackQuery) -> None:
    user, character = await _get_character(callback.from_user)
    jail_left = await _check_jail(character)
    if jail_left > 0:
        await callback.answer(f"Ты в тюрьме ещё {jail_left // 60} мин.", show_alert=True)
        return

    if character["cash"] < BET_DEFAULT:
        await callback.answer("Недостаточно денег для ставки.", show_alert=True)
        return

    db = await get_db()

    number = random.randint(0, 36)
    if number == 0:
        result_color = "green"
    else:
        # простая модель: чётное — чёрное, нечётное — красное
        result_color = "black" if number % 2 == 0 else "red"

    win = False
    multiplier = 0

    if color == "red" and result_color == "red":
        win = True
        multiplier = 2
    elif color == "black" and result_color == "black":
        win = True
        multiplier = 2
    elif color == "green" and result_color == "green":
        win = True
        multiplier = 14

    delta = 0
    if win:
        delta = BET_DEFAULT * (multiplier - 1)
        result_text = f"Выигрыш! Коэффициент x{multiplier}."
    else:
        delta = -BET_DEFAULT
        result_text = "Проигрыш. Удача отвернулась."

    if delta != 0:
        await db.execute(
            "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
            (delta, user["id"]),
        )
        await db.commit()

    cursor = await db.execute("SELECT * FROM characters WHERE user_id = ?", (user["id"],))
    character = await cursor.fetchone()

    color_text = {
        "red": "красное",
        "black": "чёрное",
        "green": "зеро",
    }[color]

    result_color_text = "зеро" if result_color == "green" else ("красное" if result_color == "red" else "чёрное")

    text = (
        "<b>Рулетка</b>\n"
        f"Ставка на {color_text}.\n"
        f"Выпало число {number} ({result_color_text}).\n\n"
        f"{result_text}\n\n"
        f"Твой баланс: ${character['cash']}"
    )

    await callback.message.edit_text(text, reply_markup=create_casino_keyboard())
    await callback.answer()


@router.callback_query(F.data == "casino_roulette_red")
async def callback_casino_roulette_red(callback: types.CallbackQuery) -> None:
    await _roulette_spin("red", callback)


@router.callback_query(F.data == "casino_roulette_black")
async def callback_casino_roulette_black(callback: types.CallbackQuery) -> None:
    await _roulette_spin("black", callback)


@router.callback_query(F.data == "casino_roulette_green")
async def callback_casino_roulette_green(callback: types.CallbackQuery) -> None:
    await _roulette_spin("green", callback)


@router.callback_query(F.data == "casino_slots")
async def callback_casino_slots(callback: types.CallbackQuery) -> None:
    user, character = await _get_character(callback.from_user)
    jail_left = await _check_jail(character)
    if jail_left > 0:
        await callback.answer(f"Ты в тюрьме ещё {jail_left // 60} мин.", show_alert=True)
        return

    if character["cash"] < BET_DEFAULT:
        await callback.answer("Недостаточно денег для ставки.", show_alert=True)
        return

    db = await get_db()

    symbols = ["🍒", "🍋", "💎", "7️⃣", "⭐"]
    reels = [random.choice(symbols) for _ in range(3)]

    win = 0
    if reels[0] == reels[1] == reels[2]:
        # три одинаковых — крупный выигрыш
        win = BET_DEFAULT * 10
    elif reels[0] == reels[1] or reels[1] == reels[2] or reels[0] == reels[2]:
        # две одинаковых — небольшой выигрыш
        win = BET_DEFAULT * 2
    else:
        win = 0

    delta = -BET_DEFAULT
    result_text = "Ничего особенного. Ты проиграл ставку."
    if win > 0:
        delta = win - BET_DEFAULT
        if win >= BET_DEFAULT * 10:
            result_text = "ДЖЕКПОТ! Три одинаковых символа!"
        else:
            result_text = "Есть совпадение! Небольшой выигрыш."

    if delta != 0:
        await db.execute(
            "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
            (delta, user["id"]),
        )
        await db.commit()

    cursor = await db.execute("SELECT * FROM characters WHERE user_id = ?", (user["id"],))
    character = await cursor.fetchone()

    text = (
        "<b>Слоты</b>\n"
        f"Барабаны: {' '.join(reels)}\n\n"
        f"{result_text}\n\n"
        f"Твой баланс: ${character['cash']}"
    )

    await callback.message.edit_text(text, reply_markup=create_casino_keyboard())
    await callback.answer()
