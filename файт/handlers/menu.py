from aiogram import Bot, Router, F, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from database import get_or_create_user, get_or_create_character

router = Router()


def create_main_menu_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="📇 Профиль", callback_data="open_profile"),
        ],
        [
            InlineKeyboardButton(text="🎰 Казино", callback_data="open_casino"),
            InlineKeyboardButton(text="🎒 Инвентарь", callback_data="open_inventory"),
        ],
        [
            InlineKeyboardButton(text="🎁 Награды", callback_data="open_rewards"),
            InlineKeyboardButton(text="⚖ Законы", callback_data="open_laws"),
        ],
        [
            InlineKeyboardButton(text="💼 Работа", callback_data="open_jobs"),
        ],
        [
            InlineKeyboardButton(text="🗺 Карта", callback_data="open_map"),
            InlineKeyboardButton(text="🛒 Магазины", callback_data="open_shops"),
        ],
        [
            InlineKeyboardButton(text="🕶️ Чёрный рынок", callback_data="open_market"),
        ],
        [
            InlineKeyboardButton(text="💱 Обмены", callback_data="open_trades"),
        ],
        [
            InlineKeyboardButton(
                text="🌆 Mini App (демо)",
                web_app=WebAppInfo(url="https://example.com/gta-rp-demo"),
            ),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def send_main_menu(chat_id: int, bot: Bot) -> None:
    await bot.send_message(
        chat_id,
        "Главное меню GTA RP:",
        reply_markup=create_main_menu_keyboard(),
    )


@router.message(Command("menu"))
async def cmd_menu(message: types.Message) -> None:
    await send_main_menu(message.chat.id, message.bot)


@router.callback_query(F.data == "open_profile")
async def callback_open_profile(callback: types.CallbackQuery) -> None:
    tg_user = callback.from_user
    user = await get_or_create_user(tg_user.id, tg_user.username or tg_user.full_name)
    character = await get_or_create_character(
        user_id=user["id"],
        nickname=tg_user.username or tg_user.full_name,
    )

    text = (
        "<b>Твой персонаж</b>\n"
        f"Ник: <code>{character['nickname']}</code>\n"
        f"Уровень: {character['level']}\n"
        f"Опыт: {character['exp']}\n"
        f"Наличные: ${character['cash']}\n"
        f"Банк: ${character['bank']}\n"
        f"Работа: {character['job']}\n"
        f"Локация: {character['location']}\n"
        f"Уровень розыска: {character['wanted_level']}\n"
        f"Выносливость: {character['stamina']}"
    )

    await callback.message.edit_text(
        text,
        reply_markup=create_main_menu_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "open_casino")
async def callback_open_casino(callback: types.CallbackQuery) -> None:
    from .casino import callback_open_casino as casino_callback
    await casino_callback(callback)


@router.callback_query(F.data == "open_inventory")
async def callback_open_inventory(callback: types.CallbackQuery) -> None:
    from .inventory import callback_open_inventory as inventory_callback
    await inventory_callback(callback)


@router.callback_query(F.data == "open_rewards")
async def callback_open_rewards(callback: types.CallbackQuery) -> None:
    from .rewards import callback_open_rewards as rewards_callback
    await rewards_callback(callback)


@router.callback_query(F.data == "open_laws")
async def callback_open_laws(callback: types.CallbackQuery) -> None:
    await callback.answer("⚖ Законы GTA RP:\n\n1. Запрещено использовать читеры\n2. Уважайте других игроков\n3. Не спамьте в чате\n4. Следуйте правилам сервера\n\nНарушение приведет к блокировке!", show_alert=True)


@router.callback_query(F.data == "open_jobs")
async def callback_open_jobs(callback: types.CallbackQuery) -> None:
    await callback.answer("💼 Работа в разработке...", show_alert=True)


@router.callback_query(F.data == "open_map")
async def callback_open_map(callback: types.CallbackQuery) -> None:
    from .map import callback_open_map as map_callback
    await map_callback(callback)


@router.callback_query(F.data == "open_shops")
async def callback_open_shops(callback: types.CallbackQuery) -> None:
    from .shops import callback_open_shops as shops_callback
    await shops_callback(callback)


@router.callback_query(F.data == "open_market")
async def callback_open_market(callback: types.CallbackQuery) -> None:
    from .market import callback_open_market as market_callback
    await market_callback(callback)


@router.callback_query(F.data == "open_trades")
async def callback_open_trades(callback: types.CallbackQuery) -> None:
    from .trades import callback_open_trades as trades_callback
    await trades_callback(callback)


@router.callback_query(F.data == "menu_main")
async def callback_menu_main(callback: types.CallbackQuery) -> None:
    await callback.message.edit_text(
        "Главное меню GTA RP:",
        reply_markup=create_main_menu_keyboard(),
    )
    await callback.answer()
