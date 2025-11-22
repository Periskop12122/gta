from aiogram import Router, F, types
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from database import get_db, get_or_create_user, get_or_create_character, get_market_listings, get_my_market_listings, cancel_market_listing, buy_market_listing
from .menu import create_main_menu_keyboard

router = Router()


async def _get_user_and_character(from_user: types.User):
    user = await get_or_create_user(from_user.id, from_user.username or from_user.full_name)
    character = await get_or_create_character(
        user_id=user["id"],
        nickname=from_user.username or from_user.full_name,
    )
    return user, character


def _market_keyboard() -> types.InlineKeyboardMarkup:
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="🛍️ Все лоты", callback_data="market_all"),
                types.InlineKeyboardButton(text="📦 Мои лоты", callback_data="market_my"),
            ],
            [
                types.InlineKeyboardButton(text="⬅️ В меню", callback_data="menu_main"),
            ],
        ],
    )


async def _build_market_main_text(character) -> str:
    lines = [
        "<b>🕶️ Чёрный рынок</b>",
        f"Наличные: ${character['cash']} | Банк: ${character['bank']}",
        "",
        "Здесь игроки продают предметы по своим ценам.",
        "Ты можешь купить чужие лоты или выставить свои предметы на продажу.",
        "",
        "📈 Выставить предметы на рынок можно через инвентарь.",
    ]
    return "\n".join(lines)


async def _build_market_listings_text(listings, character, title: str) -> str:
    lines = [
        f"<b>{title}</b>",
        f"Наличные: ${character['cash']} | Банк: ${character['bank']}",
        "",
    ]

    if not listings:
        lines.append("На рынке пока нет лотов.")
        return "\n".join(lines)

    for idx, listing in enumerate(listings, 1):
        keys = listing.keys()
        if "username" in keys:
            seller_name = listing["username"] or listing["seller_user_id"]
        else:
            seller_name = "ты"

        lines.append(
            f"{idx}. {listing['name']} — ${listing['price']} "
            f"(продавец: {seller_name})"
        )

    return "\n".join(lines)


def _market_listings_keyboard(listings) -> types.InlineKeyboardMarkup:
    rows: list[list[types.InlineKeyboardButton]] = []
    for listing in listings:
        rows.append([
            types.InlineKeyboardButton(
                text=f"🛒 Купить {listing['name']} за ${listing['price']}",
                callback_data=f"market_buy:{listing['id']}",
            ),
        ])

    rows.append([types.InlineKeyboardButton(text="⬅️ Назад", callback_data="open_market")])
    return types.InlineKeyboardMarkup(inline_keyboard=rows)


def _my_market_keyboard(listings) -> types.InlineKeyboardMarkup:
    rows: list[list[types.InlineKeyboardButton]] = []
    for listing in listings:
        rows.append([
            types.InlineKeyboardButton(
                text=f"❌ Снять {listing['name']} (${listing['price']})",
                callback_data=f"market_cancel:{listing['id']}",
            ),
        ])

    rows.append([types.InlineKeyboardButton(text="⬅️ Назад", callback_data="open_market")])
    return types.InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "open_market")
async def callback_open_market(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    text = await _build_market_main_text(character)
    await callback.message.edit_text(text, reply_markup=_market_keyboard())
    await callback.answer()


@router.callback_query(F.data == "market_all")
async def callback_market_all(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    listings = await get_market_listings()
    text = await _build_market_listings_text(listings, character, "🛍️ Все лоты на рынке")
    kb = _market_listings_keyboard(listings)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "market_my")
async def callback_market_my(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    listings = await get_my_market_listings(user["id"])
    text = await _build_market_listings_text(listings, character, "📦 Мои лоты")
    kb = _my_market_keyboard(listings)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("market_buy:"))
async def callback_market_buy(callback: types.CallbackQuery) -> None:
    try:
        _, listing_id_str = callback.data.split(":", 1)
        listing_id = int(listing_id_str)
    except Exception:
        await callback.answer("Некорректный лот.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    db = await get_db()

    cursor = await db.execute(
        """
        SELECT bml.*, i.name
        FROM black_market_listings bml
        JOIN items i ON bml.item_id = i.id
        WHERE bml.id = ? AND bml.status = 'active'
        """,
        (listing_id,),
    )
    listing = await cursor.fetchone()
    if not listing:
        await callback.answer("Лот не найден или уже продан.", show_alert=True)
        return

    if listing["seller_user_id"] == user["id"]:
        await callback.answer("Нельзя купить свой же лот.", show_alert=True)
        return

    if character["cash"] < listing["price"]:
        await callback.answer("Недостаточно наличных!", show_alert=True)
        return

    success = await buy_market_listing(listing_id, user["id"])
    if success:
        await callback.answer(f"Куплено {listing['name']} за ${listing['price']}!")
        listings = await get_market_listings()
        text = await _build_market_listings_text(listings, character, "🛍️ Все лоты на рынке")
        kb = _market_listings_keyboard(listings)
        await callback.message.edit_text(text, reply_markup=kb)
    else:
        await callback.answer("Ошибка при покупке. Попробуй еще раз.", show_alert=True)


@router.callback_query(F.data.startswith("market_cancel:"))
async def callback_market_cancel(callback: types.CallbackQuery) -> None:
    try:
        _, listing_id_str = callback.data.split(":", 1)
        listing_id = int(listing_id_str)
    except Exception:
        await callback.answer("Некорректный лот.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    success = await cancel_market_listing(listing_id, user["id"])
    if success:
        await callback.answer("Лот снят с продажи.")
        listings = await get_my_market_listings(user["id"])
        text = await _build_market_listings_text(listings, character, "📦 Мои лоты")
        kb = _my_market_keyboard(listings)
        await callback.message.edit_text(text, reply_markup=kb)
    else:
        await callback.answer("Не удалось снять лот. Возможно, его уже купили.", show_alert=True)
