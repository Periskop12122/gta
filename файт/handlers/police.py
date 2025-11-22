import time
import random

from aiogram import Router, F, types
from aiogram.filters import Command

from database import (
    get_db,
    get_or_create_user,
    get_or_create_character,
    get_or_create_pvp,
)
from .menu import create_main_menu_keyboard

router = Router()


LAWS_TEXT = (
    "<b>Законы города</b>\n\n"
    "1. Гражданские действия:\n"
    "• Работа и бизнес — законны.\n"
    "• Игра в казино — на свой страх и риск.\n\n"
    "2. Преступления:\n"
    "• Ограбление игроков (/rob) повышает уровень розыска.\n"
    "• Участие в драках (/fight) также может повысить розыск.\n"
    "• Криминал в городе (ограбления в меню города) повышает розыск.\n\n"
    "3. Полиция:\n"
    "• Полицейские могут задерживать разыскиваемых и отправлять в тюрьму.\n"
    "• За каждого задержанного преступника полиция получает награду.\n\n"
    "4. Наказания:\n"
    "• Неудачное преступление или поимка полицией — тюрьма на несколько минут.\n"
    "• В тюрьме нельзя работать, совершать преступления и играть в казино.\n"
)


async def _get_all(user_obj: types.User):
    user = await get_or_create_user(user_obj.id, user_obj.username or user_obj.full_name)
    character = await get_or_create_character(
        user_id=user["id"],
        nickname=user_obj.username or user_obj.full_name,
    )
    pvp = await get_or_create_pvp(user["id"])
    return user, character, pvp


@router.message(Command("laws"))
async def cmd_laws(message: types.Message) -> None:
    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="⬅️ В меню", callback_data="laws_back"),
            ],
        ],
    )
    await message.answer(LAWS_TEXT, reply_markup=keyboard)


@router.callback_query(F.data == "open_laws")
async def callback_open_laws(callback: types.CallbackQuery) -> None:
    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="⬅️ В меню", callback_data="laws_back"),
            ],
        ],
    )
    await callback.message.edit_text(LAWS_TEXT, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "laws_back")
async def callback_laws_back(callback: types.CallbackQuery) -> None:
    await callback.message.edit_text(
        "Главное меню GTA RP:",
        reply_markup=create_main_menu_keyboard(),
    )
    await callback.answer()


async def _build_police_text(character, pvp) -> str:
    now_ts = int(time.time())
    patrol_cd = max(0, 120 - (now_ts - int(pvp["last_police_patrol_ts"])))

    lines = [
        "<b>Полицейский департамент</b>",
        f"Текущая работа: {character['job']}",
        f"Уровень розыска: {character['wanted_level']}",
        "",
        "Патруль (поиск разыскиваемых):",
        f"Статус: {'готово' if patrol_cd == 0 else 'через ' + str(patrol_cd) + ' с'}",
    ]
    return "\n".join(lines)


def _police_keyboard(is_cop: bool) -> types.InlineKeyboardMarkup:
    rows = []
    if not is_cop:
        rows.append([
            types.InlineKeyboardButton(text="👮‍♂️ Вступить в полицию", callback_data="police_join"),
        ])
    else:
        rows.append([
            types.InlineKeyboardButton(text="🚓 Патруль", callback_data="police_patrol"),
        ])
        rows.append([
            types.InlineKeyboardButton(text="📜 Разыскиваемые", callback_data="police_wanted"),
        ])
        rows.append([
            types.InlineKeyboardButton(text="🚪 Уволиться", callback_data="police_leave"),
        ])

    rows.append([
        types.InlineKeyboardButton(text="⬅️ В меню", callback_data="police_back"),
    ])

    return types.InlineKeyboardMarkup(inline_keyboard=rows)


async def _show_police_panel(chat_or_message, user_obj: types.User, via_edit: bool = False):
    user, character, pvp = await _get_all(user_obj)
    text = await _build_police_text(character, pvp)
    kb = _police_keyboard(is_cop=(character["job"] == "полицейский"))

    if isinstance(chat_or_message, types.CallbackQuery):
        await chat_or_message.message.edit_text(text, reply_markup=kb)
        await chat_or_message.answer()
    else:
        await chat_or_message.answer(text, reply_markup=kb)


@router.message(Command("police"))
async def cmd_police(message: types.Message) -> None:
    await _show_police_panel(message, message.from_user)


@router.callback_query(F.data == "open_police")
async def callback_open_police(callback: types.CallbackQuery) -> None:
    await _show_police_panel(callback, callback.from_user, via_edit=True)


@router.callback_query(F.data == "police_back")
async def callback_police_back(callback: types.CallbackQuery) -> None:
    await callback.message.edit_text(
        "Главное меню GTA RP:",
        reply_markup=create_main_menu_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "police_join")
async def callback_police_join(callback: types.CallbackQuery) -> None:
    user, character, _ = await _get_all(callback.from_user)

    db = await get_db()
    await db.execute(
        "UPDATE characters SET job = ? WHERE user_id = ?",
        ("полицейский", user["id"]),
    )
    await db.commit()

    await _show_police_panel(callback, callback.from_user, via_edit=True)


@router.callback_query(F.data == "police_leave")
async def callback_police_leave(callback: types.CallbackQuery) -> None:
    user, character, _ = await _get_all(callback.from_user)

    db = await get_db()
    await db.execute(
        "UPDATE characters SET job = ? WHERE user_id = ?",
        ("безработный", user["id"]),
    )
    await db.commit()

    await _show_police_panel(callback, callback.from_user, via_edit=True)


@router.callback_query(F.data == "police_patrol")
async def callback_police_patrol(callback: types.CallbackQuery) -> None:
    user, character, pvp = await _get_all(callback.from_user)

    if character["job"] != "полицейский":
        await callback.answer("Ты не работаешь в полиции.", show_alert=True)
        return

    now_ts = int(time.time())
    last_ts = int(pvp["last_police_patrol_ts"])
    cd = 120
    if now_ts - last_ts < cd:
        await callback.answer(
            f"Патруль будет доступен через {cd - (now_ts - last_ts)} с.",
            show_alert=True,
        )
        return

    db = await get_db()

    # поиск разыскиваемого
    cursor = await db.execute(
        """
        SELECT c.user_id, c.wanted_level, c.jail_until, u.username
        FROM characters c
        JOIN users u ON u.id = c.user_id
        WHERE c.wanted_level > 0 AND (c.jail_until IS NULL OR c.jail_until < ?)
        ORDER BY c.wanted_level DESC
        LIMIT 1
        """,
        (now_ts,),
    )
    target = await cursor.fetchone()

    patrol_result_text = "На смене было спокойно. Никого не нашли."

    if target:
        # шанс найти преступника
        if random.random() < 0.7:
            jail_duration = 300
            reward = 500 + target["wanted_level"] * 200

            await db.execute(
                "UPDATE characters SET jail_until = ?, wanted_level = 0 WHERE user_id = ?",
                (now_ts + jail_duration, target["user_id"]),
            )
            await db.execute(
                "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
                (reward, user["id"]),
            )

            patrol_result_text = (
                "Ты задержал преступника "
                f"<code>{target['username'] or target['user_id']}</code> "
                f"(розыск {target['wanted_level']}) и получил ${reward}."
            )
        else:
            patrol_result_text = "Ты почти поймал преступника, но он ушёл."

    await db.execute(
        "UPDATE user_pvp SET last_police_patrol_ts = ? WHERE user_id = ?",
        (now_ts, user["id"]),
    )
    await db.commit()

    # обновить панель
    user, character, pvp = await _get_all(callback.from_user)
    text = await _build_police_text(character, pvp) + "\n\n" + patrol_result_text

    kb = _police_keyboard(is_cop=(character["job"] == "полицейский"))
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "police_wanted")
async def callback_police_wanted(callback: types.CallbackQuery) -> None:
    db = await get_db()
    now_ts = int(time.time())

    cursor = await db.execute(
        """
        SELECT u.username, u.tg_id, c.wanted_level
        FROM characters c
        JOIN users u ON u.id = c.user_id
        WHERE c.wanted_level > 0 AND (c.jail_until IS NULL OR c.jail_until < ?)
        ORDER BY c.wanted_level DESC
        LIMIT 10
        """,
        (now_ts,),
    )
    rows = await cursor.fetchall()

    lines = ["<b>Список разыскиваемых</b>"]
    if not rows:
        lines.append("Сейчас нет активных разыскиваемых.")
    else:
        for row in rows:
            lines.append(
                f"• {row['username'] or row['tg_id']} — розыск {row['wanted_level']} ур.",
            )

    text = "\n".join(lines)

    kb = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="⬅️ Назад", callback_data="open_police"),
            ],
        ],
    )

    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()
