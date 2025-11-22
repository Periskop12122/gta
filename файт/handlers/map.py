from aiogram import Router, F, types
from aiogram.filters import Command

from database import get_db, get_or_create_user, get_or_create_character
from .menu import create_main_menu_keyboard

router = Router()


LOCATIONS = {
    "city": "Центр",
    "casino": "Казино",
    "ghetto": "Гетто",
    "beach": "Пляж",
    "elite": "Элитный район",
}


async def _get_user_and_character(from_user: types.User):
    user = await get_or_create_user(from_user.id, from_user.username or from_user.full_name)
    character = await get_or_create_character(
        user_id=user["id"],
        nickname=from_user.username or from_user.full_name,
    )
    return user, character


async def _has_car(user_id: int) -> bool:
    db = await get_db()
    cursor = await db.execute(
        """
        SELECT 1
        FROM user_items ui
        JOIN items i ON i.id = ui.item_id
        WHERE ui.user_id = ? AND i.type = 'car'
        LIMIT 1
        """,
        (user_id,),
    )
    return await cursor.fetchone() is not None


LOCATION_BASE_MINUTES = {
    "city": 10,
    "casino": 12,
    "ghetto": 14,
    "beach": 18,
    "elite": 20,
}


async def _get_travel_time(user_id: int, location_key: str):
    base = LOCATION_BASE_MINUTES.get(location_key, 10)

    db = await get_db()
    cursor = await db.execute(
        """
        SELECT i.code, i.name, i.price
        FROM user_items ui
        JOIN items i ON i.id = ui.item_id
        WHERE ui.user_id = ? AND i.type = 'car'
        ORDER BY i.price DESC
        LIMIT 1
        """,
        (user_id,),
    )
    car = await cursor.fetchone()

    if not car:
        minutes = max(1, int(base * 1.5))
        return minutes, "пешком"

    code = car["code"]
    price = int(car["price"])

    if "bugatti" in code or "lambo" in code or "ferrari" in code:
        mult = 0.4
    elif "r8" in code or "gtr" in code or "amg" in code or "porsche" in code or price >= 70000:
        mult = 0.5
    elif "suv" in code:
        mult = 0.8
    else:
        mult = 0.9

    minutes = max(1, int(base * mult))
    return minutes, car["name"]


def _map_keyboard() -> types.InlineKeyboardMarkup:
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="🏙 Центр", callback_data="map_city"),
                types.InlineKeyboardButton(text="🎰 Казино", callback_data="map_casino"),
            ],
            [
                types.InlineKeyboardButton(text="🏚 Гетто", callback_data="map_ghetto"),
                types.InlineKeyboardButton(text="🏖 Пляж", callback_data="map_beach"),
            ],
            [
                types.InlineKeyboardButton(text="🏙 Элитный район", callback_data="map_elite"),
            ],
            [
                types.InlineKeyboardButton(text="👥 Жители", callback_data="map_residents:0"),
            ],
            [
                types.InlineKeyboardButton(text="⬅️ В меню", callback_data="map_back"),
            ],
        ],
    )


async def _get_location_residents(location: str, page: int, page_size: int = 20):
    db = await get_db()

    cursor = await db.execute(
        "SELECT COUNT(*) as cnt FROM characters WHERE location = ?",
        (location,),
    )
    row = await cursor.fetchone()
    total = int(row["cnt"]) if row else 0

    offset = max(0, page) * page_size

    cursor = await db.execute(
        """
        SELECT c.nickname, c.level, u.username
        FROM characters c
        JOIN users u ON c.user_id = u.id
        WHERE c.location = ?
        ORDER BY c.level DESC, c.nickname
        LIMIT ? OFFSET ?
        """,
        (location, page_size, offset),
    )
    rows = await cursor.fetchall()

    return rows, total


async def _render_residents(callback: types.CallbackQuery, character, page: int) -> None:
    if page < 0:
        page = 0

    residents, total = await _get_location_residents(character["location"], page)
    page_size = 20

    lines = [
        f"<b>Жители локации {character['location']}</b>",
        f"Страница {page + 1}",
        "",
    ]

    if not residents:
        lines.append("В этой локации пока никого нет.")
    else:
        start_idx = page * page_size + 1
        for idx, row in enumerate(residents, start=start_idx):
            lines.append(f"{idx}. {row['nickname']}")

        lines.append("")
        lines.append("Чтобы открыть профиль, используй команду: игрок НИК")

    has_next = (page + 1) * page_size < total

    buttons: list[list[types.InlineKeyboardButton]] = []

    nav_row: list[types.InlineKeyboardButton] = []
    if page > 0:
        nav_row.append(
            types.InlineKeyboardButton(text="◀️ Назад", callback_data=f"map_residents:{page - 1}"),
        )
    if has_next:
        nav_row.append(
            types.InlineKeyboardButton(text="▶️ Далее", callback_data=f"map_residents:{page + 1}"),
        )

    if nav_row:
        buttons.append(nav_row)

    buttons.append([
        types.InlineKeyboardButton(text="⬅️ К карте", callback_data="open_map"),
    ])

    kb = types.InlineKeyboardMarkup(inline_keyboard=buttons)

    await callback.message.edit_text("\n".join(lines), reply_markup=kb)
    await callback.answer()


async def _render_map(message_or_callback, character, has_car: bool):
    car_text = "есть машина — ты можешь перемещаться быстрее." if has_car else "пока ходишь пешком. Машина позволит добираться быстрее (по атмосфере)."
    text = (
        "<b>Карта города</b>\n"
        f"Текущая локация: <b>{character['location']}</b>\n\n"
        "Выбери район, куда поехать.\n"
        f"Сейчас у тебя {car_text}"
    )

    kb = _map_keyboard()

    if isinstance(message_or_callback, types.CallbackQuery):
        await message_or_callback.message.edit_text(text, reply_markup=kb)
        await message_or_callback.answer()
    else:
        await message_or_callback.answer(text, reply_markup=kb)


async def _travel(callback: types.CallbackQuery, location_key: str) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    new_location = LOCATIONS[location_key]

    db = await get_db()
    await db.execute(
        "UPDATE characters SET location = ? WHERE user_id = ?",
        (new_location, user["id"]),
    )
    await db.commit()

    # Обновить данные персонажа
    cursor = await db.execute("SELECT * FROM characters WHERE user_id = ?", (user["id"],))
    character = await cursor.fetchone()

    minutes, vehicle_name = await _get_travel_time(user["id"], location_key)

    if vehicle_name == "пешком":
        travel_desc = (
            f"Ты долго добирался пешком и оказался в районе: <b>{new_location}</b>.\n"
            f"Дорога заняла примерно {minutes} мин."
        )
    else:
        travel_desc = (
            f"Ты доехал на {vehicle_name} в район: <b>{new_location}</b>.\n"
            f"Дорога заняла примерно {minutes} мин."
        )

    text = (
        "<b>Карта города</b>\n"
        f"{travel_desc}\n\n"
        f"Текущая локация: <b>{character['location']}</b>"
    )

    await callback.message.edit_text(text, reply_markup=_map_keyboard())
    await callback.answer()


@router.message(Command("map"))
async def cmd_map(message: types.Message) -> None:
    user, character = await _get_user_and_character(message.from_user)
    has_car = await _has_car(user["id"])
    await _render_map(message, character, has_car)


@router.callback_query(F.data == "open_map")
async def callback_open_map(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    has_car = await _has_car(user["id"])
    await _render_map(callback, character, has_car)
 

@router.callback_query(F.data.startswith("map_residents"))
async def callback_map_residents(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)

    data = callback.data or "map_residents:0"  # type: ignore[assignment]
    page = 0
    if ":" in data:
        try:
            _, page_str = data.split(":", 1)
            page = int(page_str)
        except Exception:
            page = 0

    await _render_residents(callback, character, page)


@router.callback_query(F.data == "map_back")
async def callback_map_back(callback: types.CallbackQuery) -> None:
    await callback.message.edit_text(
        "Главное меню GTA RP:",
        reply_markup=create_main_menu_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "map_city")
async def callback_map_city(callback: types.CallbackQuery) -> None:
    await _travel(callback, "city")


@router.callback_query(F.data == "map_casino")
async def callback_map_casino(callback: types.CallbackQuery) -> None:
    await _travel(callback, "casino")


@router.callback_query(F.data == "map_ghetto")
async def callback_map_ghetto(callback: types.CallbackQuery) -> None:
    await _travel(callback, "ghetto")


@router.callback_query(F.data == "map_beach")
async def callback_map_beach(callback: types.CallbackQuery) -> None:
    await _travel(callback, "beach")


@router.callback_query(F.data == "map_elite")
async def callback_map_elite(callback: types.CallbackQuery) -> None:
    await _travel(callback, "elite")
