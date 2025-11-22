from aiogram import Router, F, types
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from database import get_db, get_or_create_user, get_or_create_character, create_market_listing
from .menu import create_main_menu_keyboard

router = Router()


class MarketState(StatesGroup):
    entering_price = State()


async def _get_user_and_character(from_user: types.User):
    user = await get_or_create_user(from_user.id, from_user.username or from_user.full_name)
    character = await get_or_create_character(
        user_id=user["id"],
        nickname=from_user.username or from_user.full_name,
    )
    return user, character


def _inventory_keyboard() -> types.InlineKeyboardMarkup:
    """Клавиатура выбора категории инвентаря."""
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="🔫 Оружие", callback_data="inventory_type_weapon"),
                types.InlineKeyboardButton(text="💊 Патроны", callback_data="inventory_type_ammo"),
            ],
            [
                types.InlineKeyboardButton(text="🚗 Машины", callback_data="inventory_type_car"),
                types.InlineKeyboardButton(text="🏠 Дома", callback_data="inventory_type_house"),
            ],
            [
                types.InlineKeyboardButton(text="🎁 Подарки", callback_data="inventory_type_gift"),
            ],
            [
                types.InlineKeyboardButton(text="⬅️ В меню", callback_data="inventory_back"),
            ],
        ],
    )


async def _get_inventory_items_by_type(user_id: int, item_type: str):
	"""Вернуть сгруппированные предметы по типу для пользователя."""
	db = await get_db()
	cursor = await db.execute(
		"""
		SELECT i.id, i.name, i.price, COUNT(*) as cnt, MIN(ui.id) as user_item_id
		FROM user_items ui
		JOIN items i ON i.id = ui.item_id
		WHERE ui.user_id = ? AND i.type = ?
		GROUP BY i.id, i.name, i.price
		ORDER BY i.price ASC, i.name
		""",
		(user_id, item_type),
	)
	return await cursor.fetchall()


async def _build_inventory_main_text(character) -> str:
    lines = [
        "<b>Инвентарь</b>",
        f"Наличные: ${character['cash']} | Банк: ${character['bank']}",
        "",
        "Выбери категорию, чтобы посмотреть предметы и их стоимость.",
    ]
    return "\n".join(lines)


async def _build_inventory_type_text(user_id: int, character, item_type: str, title: str) -> str:
    rows = await _get_inventory_items_by_type(user_id, item_type)

    lines = [
        f"<b>{title}</b>",
        f"Наличные: ${character['cash']} | Банк: ${character['bank']}",
        "",
    ]

    if not rows:
        lines.append("Здесь пока пусто. Покупай предметы в магазинах или открывай кейсы.")
        return "\n".join(lines)

    for row in rows:
        name = row["name"]
        price = int(row["price"])
        cnt = int(row["cnt"])
        total_value = price * cnt
        lines.append(
            f"• {name} — ${price} x{cnt} (итого ${total_value})",
        )

    return "\n".join(lines)


@router.callback_query(F.data == "open_inventory")
async def callback_open_inventory(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    text = await _build_inventory_main_text(character)

    await callback.message.edit_text(text, reply_markup=_inventory_keyboard())
    await callback.answer()


def _inventory_type_keyboard(item_type: str) -> types.InlineKeyboardMarkup:
    rows = [
        [types.InlineKeyboardButton(text="💰 Продать 50%", callback_data=f"sell_type:{item_type}")],
        [types.InlineKeyboardButton(text="📈 Выставить на рынок", callback_data=f"market_type:{item_type}")],
        [types.InlineKeyboardButton(text="⬅️ Назад", callback_data="open_inventory")],
    ]
    return types.InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "inventory_type_weapon")
async def callback_inventory_weapon(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    text = await _build_inventory_type_text(user["id"], character, "weapon", "Оружие")
    kb = _inventory_type_keyboard("weapon")
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "inventory_type_ammo")
async def callback_inventory_ammo(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    text = await _build_inventory_type_text(user["id"], character, "ammo", "Патроны")
    kb = _inventory_type_keyboard("ammo")
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "inventory_type_car")
async def callback_inventory_car(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    text = await _build_inventory_type_text(user["id"], character, "car", "Машины")
    kb = _inventory_type_keyboard("car")
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "inventory_type_house")
async def callback_inventory_house(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    text = await _build_inventory_type_text(user["id"], character, "house", "Дома")
    kb = _inventory_type_keyboard("house")
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "inventory_type_gift")
async def callback_inventory_gift(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    text = await _build_inventory_type_text(user["id"], character, "gift", "Подарки")
    kb = _inventory_type_keyboard("gift")
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("market_type:"))
async def callback_market_type(callback: types.CallbackQuery) -> None:
    try:
        _, item_type = callback.data.split(":", 1)  # type: ignore[union-attr]
    except Exception:
        await callback.answer("Некорректная категория.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    items = await _get_inventory_items_by_type(user["id"], item_type)

    if not items:
        await callback.answer("В этой категории нет предметов для выставления.", show_alert=True)
        return

    rows: list[list[types.InlineKeyboardButton]] = []
    for row in items:
        item_id = row["id"]
        user_item_id = row["user_item_id"]
        name = row["name"]
        rows.append([
            types.InlineKeyboardButton(
                text=f"📈 {name}",
                callback_data=f"inv_market:{item_type}:{user_item_id}",
            ),
        ])

    rows.append([types.InlineKeyboardButton(text="⬅️ Назад", callback_data=f"inv_type:{item_type}")])
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=rows)

    await callback.message.edit_text(
        f"📈 Выбери предмет для выставления на чёрный рынок:",
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data.startswith("inv_type:"))
async def callback_inv_type(callback: types.CallbackQuery) -> None:
    try:
        _, item_type = callback.data.split(":", 1)  # type: ignore[union-attr]
    except Exception:
        await callback.answer("Некорректная категория.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    title = TYPE_TO_RU.get(item_type, "Инвентарь")
    text = await _build_inventory_type_text(user["id"], character, item_type, title)
    kb = _inventory_type_keyboard(item_type)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("sell_type:"))
async def callback_sell_type(callback: types.CallbackQuery) -> None:
    try:
        _, item_type = callback.data.split(":", 1)  # type: ignore[union-attr]
    except Exception:
        await callback.answer("Некорректная категория.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    got = await _sell_items_of_type(user["id"], item_type)
    if got <= 0:
        await callback.answer("Нет предметов для продажи.", show_alert=True)
        return
    await callback.answer(f"Продано всё за ${got}.", show_alert=True)
    text = await _build_inventory_type_text(user["id"], character, item_type, TYPE_TO_RU[item_type])
    kb = _inventory_type_keyboard(item_type)
    await callback.message.edit_text(text, reply_markup=kb)


TYPE_TO_RU = {
    "weapon": "Оружие",
    "ammo": "Патроны",
    "car": "Машины",
    "house": "Дома",
    "gift": "Подарки",
}


@router.callback_query(F.data.startswith("inv_sell:"))
async def callback_inv_sell_one(callback: types.CallbackQuery) -> None:
    try:
        _, item_type, item_id_str = callback.data.split(":", 2)  # type: ignore[union-attr]
        item_id = int(item_id_str)
    except Exception:
        await callback.answer("Некорректный предмет.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    db = await get_db()

    cursor = await db.execute(
        "SELECT i.*, ui.id AS user_item_id FROM user_items ui JOIN items i ON ui.item_id = i.id WHERE ui.user_id = ? AND ui.id = ?",
        (user["id"], item_id),
    )
    row = await cursor.fetchone()
    if not row:
        await callback.answer("У тебя нет такого предмета.", show_alert=True)
        return

    sell_price = row["price"] // 2
    await db.execute("DELETE FROM user_items WHERE id = ?", (item_id,))
    await db.execute("UPDATE characters SET cash = cash + ? WHERE user_id = ?", (sell_price, user["id"]))
    await db.commit()

    await callback.answer(f"Продано {row['name']} за ${sell_price}.")
    text = await _build_inventory_type_text(user["id"], character, item_type, TYPE_TO_RU[item_type])
    kb = _inventory_type_keyboard(item_type)
    await callback.message.edit_text(text, reply_markup=kb)


@router.callback_query(F.data.startswith("inv_market:"))
async def callback_inv_market(callback: types.CallbackQuery, state: FSMContext) -> None:
    try:
        _, item_type, item_id_str = callback.data.split(":", 2)  # type: ignore[union-attr]
        item_id = int(item_id_str)
    except Exception:
        await callback.answer("Некорректный предмет.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    db = await get_db()

    cursor = await db.execute(
        "SELECT i.*, ui.id AS user_item_id FROM user_items ui JOIN items i ON ui.item_id = i.id WHERE ui.user_id = ? AND ui.id = ?",
        (user["id"], item_id),
    )
    row = await cursor.fetchone()
    if not row:
        await callback.answer("У тебя нет такого предмета.", show_alert=True)
        return

    await state.set_state(MarketState.entering_price)
    await state.update_data(user_item_id=row["user_item_id"], item_type=item_type)

    await callback.message.edit_text(
        f"Выставить на рынок: {row['name']}\n\n"
        f"Базовая цена: ${row['price']}\n"
        f"Ты можешь установить любую цену выше $0.\n\n"
        "Введи цену (только число):",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="❌ Отмена", callback_data=f"inv_type:{item_type}")]
        ])
    )
    await callback.answer()


@router.message(F.text & ~F.command, MarketState.entering_price)
async def handle_market_price_input(message: types.Message, state: FSMContext) -> None:
    try:
        price = int(message.text.strip())
        if price <= 0:
            await message.reply("Цена должна быть положительным числом.")
            return
    except ValueError:
        await message.reply("Введи корректное число.")
        return

    data = await state.get_data()
    user_item_id = data.get("user_item_id")
    item_type = data.get("item_type")
    if not user_item_id or not item_type:
        await message.reply("Не удалось определить предмет для выставления. Попробуй ещё раз через инвентарь.")
        await state.clear()
        return

    db = await get_db()
    user, character = await _get_user_and_character(message.from_user)

    cursor = await db.execute(
        "SELECT i.*, ui.id AS user_item_id FROM user_items ui JOIN items i ON ui.item_id = i.id WHERE ui.user_id = ? AND ui.id = ?",
        (user["id"], user_item_id),
    )
    row = await cursor.fetchone()
    if not row:
        await message.reply("Не удалось найти предмет для выставления.")
        await state.clear()
        return

    listing_id = await create_market_listing(user["id"], row["id"], row["user_item_id"], price)
    await state.clear()

    await message.reply(
        f"✅ Предмет '{row['name']}' выставлен на чёрный рынок за ${price}.\n"
        f"ID лота: {listing_id}\n\n"
        "Ты можешь отменить лот в 'Мои лоты' в меню чёрного рынка."
    )

    text = await _build_inventory_type_text(user["id"], character, row["type"], TYPE_TO_RU[row["type"]])
    kb = _inventory_type_keyboard(row["type"])
    await message.reply(text, reply_markup=kb)


async def _sell_items_of_type(user_id: int, item_type: str) -> int:
    db = await get_db()
    cursor = await db.execute(
        """
        SELECT ui.id, i.price
        FROM user_items ui
        JOIN items i ON i.id = ui.item_id
        WHERE ui.user_id = ? AND i.type = ? AND i.price > 0
        """,
        (user_id, item_type),
    )
    rows = await cursor.fetchall()
    if not rows:
        return 0

    total_cash = sum(int(row["price"]) // 2 for row in rows)
    item_ids = [int(row["id"]) for row in rows]

    await db.execute(
        f"DELETE FROM user_items WHERE id IN ({','.join('?' for _ in item_ids)})",
        item_ids,
    )
    await db.execute(
        "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
        (total_cash, user_id),
    )
    await db.commit()

    return total_cash


@router.callback_query(F.data == "inventory_back")
async def callback_inventory_back(callback: types.CallbackQuery) -> None:
    await callback.message.edit_text(
        "Главное меню GTA RP:",
        reply_markup=create_main_menu_keyboard(),
    )
    await callback.answer()
