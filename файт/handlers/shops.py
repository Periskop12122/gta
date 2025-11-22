import random

from aiogram import Router, F, types

from database import get_db, get_or_create_user, get_or_create_character
from .menu import create_main_menu_keyboard

router = Router()


HOUSE_DISTRICTS = {
    "house_small": ("Гетто", "очень дешёвый дом, низкая безопасность"),
    "house_ghetto_room": ("Гетто", "самый бюджетный вариант жилья"),
    "house_ghetto_hostel": ("Гетто", "дешёвое место с шумными соседями"),
    "house_ghetto_motel": ("Гетто", "сомнительный мотель на окраине"),
    "house_ghetto_old": ("Гетто", "старая квартира в неблагополучном районе"),
    "house_ghetto_garage": ("Гетто", "гараж, переоборудованный под жильё"),
    "house_apartment_center": ("Центр", "средний класс, рядом с деловым районом"),
    "house_center_studio": ("Центр", "небольшая студия для начала жизни в городе"),
    "house_center_small": ("Центр", "уютная квартира в центре"),
    "house_center_loft": ("Центр", "лофт для обеспеченных жителей"),
    "house_center_duplex": ("Центр", "двухуровневая квартира для семьи"),
    "house_beach": ("Пляж", "дорогой дом у океана"),
    "house_beach_apartment": ("Пляж", "апартаменты с видом на море"),
    "house_beach_bungalow": ("Пляж", "частное бунгало на пляже"),
    "house_beach_townhouse": ("Пляж", "закрытый таунхаус у воды"),
    "house_villa_hills": ("Элитный район", "закрытая вилла в холмах"),
    "house_elite_villa": ("Элитный район", "элитная вилла с охраной"),
    "house_elite_penthouse_deluxe": ("Элитный район", "люксовый пентхаус"),
    "house_elite_mansion": ("Элитный район", "крупный особняк для самых богатых"),
}


async def _get_user_and_character(from_user: types.User):
    user = await get_or_create_user(from_user.id, from_user.username or from_user.full_name)
    character = await get_or_create_character(
        user_id=user["id"],
        nickname=from_user.username or from_user.full_name,
    )
    return user, character


async def _ensure_city_location(callback: types.CallbackQuery, character) -> bool:
    if character["location"] != "Центр":
        await callback.answer("Магазины доступны в центре Лос-Сантос. Приедь туда через карту.", show_alert=True)
        return False
    return True


def _shops_main_keyboard() -> types.InlineKeyboardMarkup:
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="🔫 Оружейный", callback_data="shop_weapons"),
                types.InlineKeyboardButton(text="🚗 Автосалон", callback_data="shop_cars"),
            ],
            [
                types.InlineKeyboardButton(text="🏠 Недвижимость", callback_data="shop_houses"),
                types.InlineKeyboardButton(text="🎁 Подарки", callback_data="shop_gifts"),
            ],
            [
                types.InlineKeyboardButton(text="💊 Патроны", callback_data="shop_ammo"),
            ],
            [
                types.InlineKeyboardButton(text="📦 Кейсы", callback_data="shop_cases"),
            ],
            [
                types.InlineKeyboardButton(text="⬅️ В меню", callback_data="shops_back"),
            ],
        ],
    )


async def _render_shops_root(callback: types.CallbackQuery) -> None:
    _, character = await _get_user_and_character(callback.from_user)
    text = (
        "<b>Магазины Лос-Сантос</b>\n\n"
        "Здесь ты можешь купить оружие, машины, дома и открыть кейсы.\n"
        "Подарки — эксклюзивные вещи, которые в основном выпадают из кейсов и ивентов."
    )
    await callback.message.edit_text(text, reply_markup=_shops_main_keyboard())
    await callback.answer()


async def _render_shop(callback: types.CallbackQuery, item_type: str, title: str) -> None:
    user, character = await _get_user_and_character(callback.from_user)

    if not await _ensure_city_location(callback, character):
        return

    db = await get_db()

    cursor = await db.execute(
        "SELECT id, name, price, rarity, code FROM items WHERE type = ? AND price > 0 ORDER BY price ASC",
        (item_type,),
    )
    rows = await cursor.fetchall()

    lines = [
        f"<b>{title}</b>",
        f"Твои наличные: ${character['cash']}",
        "",
    ]

    buttons: list[list[types.InlineKeyboardButton]] = []

    if not rows:
        lines.append("Пока что здесь нет товаров. Загляни позже или попробуй открыть кейсы.")
    else:
        for row in rows:
            if item_type == "house":
                district, econ = HOUSE_DISTRICTS.get(row["code"], ("Район не указан", ""))
                extra = f" — район: {district}"
                if econ:
                    extra += f" ({econ})"
                line = f"• {row['name']} — ${row['price']} ({row['rarity']}){extra}"
            else:
                line = f"• {row['name']} — ${row['price']} ({row['rarity']})"

            lines.append(line)
            buttons.append([
                types.InlineKeyboardButton(
                    text=f"Купить {row['name']} — ${row['price']}",
                    callback_data=f"buy_item:{row['id']}",
                ),
            ])

    buttons.append([
        types.InlineKeyboardButton(text="⬅️ К магазинам", callback_data="open_shops"),
    ])

    text = "\n".join(lines)
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=buttons)

    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "shop_cases")
async def callback_shop_cases(callback: types.CallbackQuery) -> None:
    await _render_shop(callback, "case", "Кейсы")


@router.callback_query(F.data == "open_shops")
async def callback_open_shops(callback: types.CallbackQuery) -> None:
    await _render_shops_root(callback)


@router.callback_query(F.data == "shops_back")
async def callback_shops_back(callback: types.CallbackQuery) -> None:
    await callback.message.edit_text(
        "Главное меню GTA RP:",
        reply_markup=create_main_menu_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "shop_weapons")
async def callback_shop_weapons(callback: types.CallbackQuery) -> None:
    await _render_shop(callback, "weapon", "Оружейный магазин")


@router.callback_query(F.data == "shop_cars")
async def callback_shop_cars(callback: types.CallbackQuery) -> None:
    await _render_shop(callback, "car", "Автосалон")


@router.callback_query(F.data == "shop_houses")
async def callback_shop_houses(callback: types.CallbackQuery) -> None:
    await _render_shop(callback, "house", "Агентство недвижимости")


@router.callback_query(F.data == "shop_gifts")
async def callback_shop_gifts(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)

    text = (
        "<b>Магазин подарков</b>\n\n"
        "Эксклюзивные подарки (медведи, кольца и др.) в основном выпадают из кейсов и ивентов.\n"
        "Иногда админы могут выдавать их как призы.\n\n"
        f"Твои наличные: ${character['cash']}"
    )

    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="⬅️ К магазинам", callback_data="open_shops"),
            ],
        ],
    )

    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("buy_item:"))
async def callback_buy_item(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)

    if not await _ensure_city_location(callback, character):
        return

    db = await get_db()

    try:
        _, item_id_str = callback.data.split(":", 1)  # type: ignore[union-attr]
        item_id = int(item_id_str)
    except Exception:
        await callback.answer("Некорректный товар.", show_alert=True)
        return

    cursor = await db.execute(
        "SELECT id, name, price, type, code FROM items WHERE id = ?",
        (item_id,),
    )
    item = await cursor.fetchone()
    if not item or int(item["price"]) <= 0:
        await callback.answer("Товар недоступен для покупки.", show_alert=True)
        return

    price = int(item["price"])
    if int(character["cash"]) < price:
        await callback.answer("Недостаточно наличных.", show_alert=True)
        return

    await db.execute(
        "UPDATE characters SET cash = cash - ? WHERE user_id = ?",
        (price, user["id"]),
    )

    # Особая логика для кейсов: открываем сразу после покупки
    if item["type"] == "case":
        info_text = await _open_case(db, user["id"], item["code"])
        await db.commit()

        await callback.answer(info_text, show_alert=True)

        # Перерисуем раздел кейсов
        await _render_shop(callback, "case", "Кейсы")
        return

    # Обычные предметы просто добавляем в инвентарь
    await db.execute(
        "INSERT INTO user_items (user_id, item_id) VALUES (?, ?)",
        (user["id"], item["id"]),
    )
    await db.commit()

    extra_info = ""
    if item["type"] == "house":
        district, econ = HOUSE_DISTRICTS.get(item["code"], ("Район не указан", ""))
        extra_info = f"\nРайон: {district}"
        if econ:
            extra_info += f" — {econ}"

    await callback.answer(f"Ты купил: {item['name']}{extra_info}", show_alert=True)

    shop_type = item["type"]

    if shop_type == "weapon":
        await _render_shop(callback, "weapon", "Оружейный магазин")
    elif shop_type == "car":
        await _render_shop(callback, "car", "Автосалон")
    elif shop_type == "house":
        await _render_shop(callback, "house", "Агентство недвижимости")
    elif shop_type == "case":
        await _render_shop(callback, "case", "Кейсы")
    else:
        # На всякий случай вернёмся к корню магазинов
        await _render_shops_root(callback)


async def _open_case(db, user_id: int, case_code: str) -> str:
    """Открыть кейс по его коду и выдать награды."""
    info_lines = []

    if case_code == "case_money":
        # Кейс с деньгами
        money = random.randint(3000, 15000)
        await db.execute(
            "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
            (money, user_id),
        )
        info_lines.append(f"Ты открыл кейс с деньгами и получил ${money}.")

    elif case_code == "case_gift":
        # Кейс с подарками
        cursor = await db.execute(
            "SELECT id, name FROM items WHERE type = 'gift' ORDER BY RANDOM() LIMIT 1",
        )
        gift = await cursor.fetchone()
        if gift:
            await db.execute(
                "INSERT INTO user_items (user_id, item_id) VALUES (?, ?)",
                (user_id, gift["id"]),
            )
            info_lines.append(f"Ты открыл кейс с подарками и получил: {gift['name']}.")
        else:
            info_lines.append("Кейс с подарками пуст... Обратись к админам.")

    elif case_code == "case_car":
        # Кейс с машинами
        cursor = await db.execute(
            "SELECT id, name FROM items WHERE type = 'car' ORDER BY RANDOM() LIMIT 1",
        )
        car = await cursor.fetchone()
        if car:
            await db.execute(
                "INSERT INTO user_items (user_id, item_id) VALUES (?, ?)",
                (user_id, car["id"]),
            )
            info_lines.append(f"Тебе выпала машина: {car['name']}.")
        else:
            info_lines.append("Кейс с машинами пуст... Обратись к админам.")

    else:
        info_lines.append("Неизвестный тип кейса. Награды не выданы.")

    return "\n".join(info_lines)
