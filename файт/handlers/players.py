from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
import time

from database import get_db, get_or_create_user, get_or_create_character

router = Router()

_active_chats: dict[int, int] = {}


async def _get_user_and_character(from_user: types.User):
    user = await get_or_create_user(from_user.id, from_user.username or from_user.full_name)
    character = await get_or_create_character(
        user_id=user["id"],
        nickname=from_user.username or from_user.full_name,
    )
    return user, character


async def _maybe_forward_chat(message: types.Message) -> None:
    user_id = message.from_user.id
    if user_id not in _active_chats:
        return
    partner_id = _active_chats[user_id]
    if partner_id not in _active_chats or _active_chats[partner_id] != user_id:
        # Чат был разорван с другой стороны
        _active_chats.pop(user_id, None)
        await message.reply("Чат был завершён.")
        return

    partner_row = await _get_user_with_character_by_internal_id(partner_id)
    if not partner_row:
        await message.reply("Собеседник не найден.")
        return

    try:
        await message.bot.send_message(
            partner_row["tg_id"],
            f"🗨️ {message.from_user.username or message.from_user.full_name}:\n{message.text}",
            reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
                [types.InlineKeyboardButton(text="🔚 Завершить чат", callback_data="chat_end")]
            ])
        )
    except Exception:
        await message.reply("Не удалось отправить сообщение собеседнику.")


async def _handle_player_profile_command(message: types.Message) -> None:
    if not message.text:
        return
    parts = message.text.strip().split(maxsplit=1)
    if len(parts) < 2:
        await message.reply("Укажи ник игрока. Пример: игрок Nickname")
        return

    target_nickname = parts[1].strip()
    if not target_nickname:
        await message.reply("Укажи ник игрока. Пример: игрок Nickname")
        return

    user, character = await _get_user_and_character(message.from_user)
    db = await get_db()
    cursor = await db.execute(
        """
        SELECT c.user_id, c.nickname, c.level, c.cash, c.bank, c.job, c.location, c.wanted_level,
               u.tg_id, u.username
        FROM characters c
        JOIN users u ON c.user_id = u.id
        WHERE c.nickname = ?
        LIMIT 1
        """,
        (target_nickname,),
    )
    target = await cursor.fetchone()
    if not target:
        await message.reply("Игрок с таким ником не найден.")
        return

    if target["location"] != character["location"]:
        await message.reply("Вы в разных городах. Для взаимодействия нужно быть в одном городе.")
        return

    if int(target["tg_id"]) == message.from_user.id:
        await message.reply("Это твой собственный персонаж.")
        return

    text = (
        "<b>Профиль игрока</b>\n"
        f"Ник: <code>{target['nickname']}</code>\n"
        f"Локация: {target['location']}\n"
        f"Уровень: {target['level']}\n"
        f"Наличные: ${target['cash']}\n"
        f"Банк: ${target['bank']}\n"
        f"Работа: {target['job']}\n"
        f"Уровень розыска: {target['wanted_level']}\n"
    )

    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="Обмен", callback_data="open_trades"),
            ],
            [
                types.InlineKeyboardButton(
                    text="Поздороваться",
                    callback_data=f"player_greet:{target['user_id']}",
                ),
            ],
            [
                types.InlineKeyboardButton(
                    text="Запрос в друзья",
                    callback_data=f"player_friend:{target['user_id']}",
                ),
            ],
            [
                types.InlineKeyboardButton(text="Друзья", callback_data="player_friends_list"),
            ],
            [
                types.InlineKeyboardButton(text="Назад", callback_data="open_map"),
            ],
        ],
    )

    await message.reply(text, reply_markup=keyboard)


@router.message(F.text)
async def handle_text(message: types.Message) -> None:
    if not message.text:
        return
    text = message.text.strip()
    lower = text.lower()
    if lower.startswith("игрок "):
        await _handle_player_profile_command(message)
    elif lower.startswith("обмен "):
        await _handle_trade_by_nick(message)
    else:
        await _maybe_forward_chat(message)


async def _handle_trade_by_nick(message: types.Message) -> None:
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.reply("Укажи ник игрока: обмен <ник>")
        return
    target_nickname = parts[1].strip()
    if not target_nickname:
        await message.reply("Укажи ник игрока: обмен <ник>")
        return

    user, character = await _get_user_and_character(message.from_user)
    db = await get_db()
    cursor = await db.execute(
        """
        SELECT c.user_id, c.nickname, c.location
        FROM characters c
        WHERE c.nickname = ?
        LIMIT 1
        """,
        (target_nickname,),
    )
    target = await cursor.fetchone()
    if not target:
        await message.reply("Игрок с таким ником не найден.")
        return

    if target["location"] != character["location"]:
        await message.reply("Вы в разных локациях. Для обмена нужно быть в одном месте.")
        return

    if target["user_id"] == user["id"]:
        await message.reply("Нельзя обмениваться с самим собой.")
        return

    # Запускаем FSM-процесс обмена из trades.py
    from .trades import TradeState
    from aiogram.fsm.context import FSMContext

    # Импортируем state через middleware, если доступно, или через bot
    # Здесь просто сообщаем, что нужно использовать команду /exchange или кнопку
    await message.reply(
        f"Игрок {target_nickname} найден. Теперь начни процесс обмена через меню:\n"
        "💱 Обмены → 💱 Предложить обмен\n\n"
        "Или используй команду: /exchange"
    )


async def _get_user_with_character_by_internal_id(user_id: int):
    db = await get_db()
    cursor = await db.execute(
        """
        SELECT u.id, u.tg_id, u.username,
               c.nickname, c.location
        FROM users u
        JOIN characters c ON c.user_id = u.id
        WHERE u.id = ?
        """,
        (user_id,),
    )
    return await cursor.fetchone()


@router.callback_query(F.data.startswith("player_greet:"))
async def callback_player_greet(callback: types.CallbackQuery) -> None:
    try:
        _, target_id_str = callback.data.split(":", 1)  # type: ignore[union-attr]
        target_user_id = int(target_id_str)
    except Exception:
        await callback.answer("Некорректный игрок.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    target = await _get_user_with_character_by_internal_id(target_user_id)
    if not target:
        await callback.answer("Игрок не найден.", show_alert=True)
        return

    if target["location"] != character["location"]:
        await callback.answer("Вы в разных городах. Для взаимодействия нужно быть в одном городе.", show_alert=True)
        return

    if int(target["tg_id"]) == callback.from_user.id:
        await callback.answer("Нельзя поздороваться с самим собой.", show_alert=True)
        return

    bot = callback.message.bot

    try:
        await bot.send_message(
            target["tg_id"],
            f"Игрок {character['nickname']} поздоровался с вами. Хотите начать общение?",
            reply_markup=types.InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        types.InlineKeyboardButton(
                            text="Да",
                            callback_data=f"player_chat_accept:{user['id']}",
                        ),
                        types.InlineKeyboardButton(
                            text="Нет",
                            callback_data=f"player_chat_decline:{user['id']}",
                        ),
                    ],
                ],
            ),
        )
    except Exception:
        await callback.answer("Не удалось отправить сообщение игроку.", show_alert=True)
        return

    await callback.answer("Приветствие отправлено.")


@router.callback_query(F.data.startswith("player_chat_accept:"))
async def callback_player_chat_accept(callback: types.CallbackQuery) -> None:
    try:
        _, from_id_str = callback.data.split(":", 1)  # type: ignore[union-attr]
        from_user_id = int(from_id_str)
    except Exception:
        await callback.answer("Ошибка данных.", show_alert=True)
        return

    db = await get_db()
    cursor = await db.execute(
        "SELECT tg_id FROM users WHERE id = ?",
        (from_user_id,),
    )
    row = await cursor.fetchone()
    if not row:
        await callback.answer("Игрок не найден.", show_alert=True)
        return

    from_tg_id = int(row["tg_id"])
    to_tg_id = callback.from_user.id

    _active_chats[from_tg_id] = to_tg_id
    _active_chats[to_tg_id] = from_tg_id

    bot = callback.message.bot

    await callback.answer("Вы начали общение.")

    try:
        await bot.send_message(
            from_tg_id,
            "Игрок принял приветствие. Теперь вы можете общаться в этом боте.",
            reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
                [types.InlineKeyboardButton(text="🔚 Завершить чат", callback_data="chat_end")]
            ])
        )
        await bot.send_message(
            to_tg_id,
            "Вы начали общение. Пишите сообщения, и бот будет пересылать их собеседнику.",
            reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
                [types.InlineKeyboardButton(text="🔚 Завершить чат", callback_data="chat_end")]
            ])
        )
    except Exception:
        return


@router.callback_query(F.data == "chat_end")
async def callback_chat_end(callback: types.CallbackQuery) -> None:
    user_id = callback.from_user.id
    partner_id = _active_chats.get(user_id)
    if not partner_id:
        await callback.answer("Чат не найден.", show_alert=True)
        return

    # Удаляем чат у обоих
    _active_chats.pop(user_id, None)
    _active_chats.pop(partner_id, None)

    # Уведомляем второго
    partner_row = await _get_user_with_character_by_internal_id(partner_id)
    if partner_row:
        try:
            await callback.message.bot.send_message(
                partner_row["tg_id"],
                "🔚 Собеседник завершил чат.",
                reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
                    [types.InlineKeyboardButton(text="⬅️ В меню", callback_data="menu_main")]
                ])
            )
        except Exception:
            pass

    await callback.answer("Чат завершён.")
    await callback.message.edit_text(
        "🔚 Ты завершил чат.",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="⬅️ В меню", callback_data="menu_main")]
        ])
    )


@router.callback_query(F.data.startswith("player_chat_decline:"))
async def callback_player_chat_decline(callback: types.CallbackQuery) -> None:
    await callback.answer("Вы отказались от общения.", show_alert=True)


@router.callback_query(F.data.startswith("friend_accept:"))
async def callback_friend_accept(callback: types.CallbackQuery) -> None:
    try:
        _, from_id_str = callback.data.split(":", 1)
        from_user_id = int(from_id_str)
    except Exception:
        await callback.answer("Ошибка данных.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    db = await get_db()

    # Проверим, что есть запрос
    cursor = await db.execute(
        "SELECT id FROM friend_requests WHERE from_user_id = ? AND to_user_id = ? AND status = 'pending'",
        (from_user_id, user["id"])
    )
    req = await cursor.fetchone()
    if not req:
        await callback.answer("Запрос не найден.", show_alert=True)
        return

    # Обновим статус запроса
    await db.execute(
        "UPDATE friend_requests SET status = 'accepted' WHERE id = ?",
        (req["id"],)
    )
    # Добавим в друзья (обе стороны)
    now = int(time.time())
    await db.execute(
        "INSERT OR IGNORE INTO friends (user_id, friend_user_id, created_at) VALUES (?, ?, ?)",
        (user["id"], from_user_id, now)
    )
    await db.execute(
        "INSERT OR IGNORE INTO friends (user_id, friend_user_id, created_at) VALUES (?, ?, ?)",
        (from_user_id, user["id"], now)
    )
    await db.commit()

    # Уведомим второго
    from_row = await _get_user_with_character_by_internal_id(from_user_id)
    if from_row:
        try:
            await callback.message.bot.send_message(
                from_row["tg_id"],
                f"✅ {character['nickname']} принял(а) твой запрос в друзья! Теперь вы друзья."
            )
        except Exception:
            pass

    await callback.answer("Теперь вы друзья!")
    await callback.message.edit_text(
        "✅ Ты принял(а) запрос в друзья.",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="⬅️ В меню", callback_data="menu_main")]
        ])
    )


@router.callback_query(F.data.startswith("friend_reject:"))
async def callback_friend_reject(callback: types.CallbackQuery) -> None:
    try:
        _, from_id_str = callback.data.split(":", 1)
        from_user_id = int(from_id_str)
    except Exception:
        await callback.answer("Ошибка данных.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    db = await get_db()

    cursor = await db.execute(
        "SELECT id FROM friend_requests WHERE from_user_id = ? AND to_user_id = ? AND status = 'pending'",
        (from_user_id, user["id"])
    )
    req = await cursor.fetchone()
    if not req:
        await callback.answer("Запрос не найден.", show_alert=True)
        return

    await db.execute(
        "UPDATE friend_requests SET status = 'rejected' WHERE id = ?",
        (req["id"],)
    )
    await db.commit()

    from_row = await _get_user_with_character_by_internal_id(from_user_id)
    if from_row:
        try:
            await callback.message.bot.send_message(
                from_row["tg_id"],
                f"❌ {character['nickname']} отклонил(а) твой запрос в друзья."
            )
        except Exception:
            pass

    await callback.answer("Ты отклонил(а) запрос в друзья.")
    await callback.message.edit_text(
        "❌ Ты отклонил(а) запрос в друзья.",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="⬅️ В меню", callback_data="menu_main")]
        ])
    )


@router.callback_query(F.data == "player_friends_list")
async def callback_player_friends_list(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    db = await get_db()

    cursor = await db.execute(
        """
        SELECT f.friend_user_id, c.nickname, c.location, u.username
        FROM friends f
        JOIN characters c ON f.friend_user_id = c.user_id
        LEFT JOIN users u ON c.user_id = u.id
        WHERE f.user_id = ?
        ORDER BY c.nickname
        """,
        (user["id"],)
    )
    rows = await cursor.fetchall()

    lines = [
        f"<b>👥 Друзья {character['nickname']}</b>",
        f"Наличные: ${character['cash']} | Банк: ${character['bank']}",
        "",
    ]

    if not rows:
        lines.append("У тебя пока нет друзей.")
    else:
        lines.append("Твои друзья (можно выбрать для взаимодействия):")
        for row in rows:
            name = row["nickname"]
            loc = row["location"]
            lines.append(f"• {name} (в {loc})")

    kb = types.InlineKeyboardMarkup(inline_keyboard=[])
    if rows:
        for row in rows:
            kb.inline_keyboard.append([
                types.InlineKeyboardButton(
                    text=f"👤 {row['nickname']}",
                    callback_data=f"player_friend_profile:{row['friend_user_id']}"
                )
            ])

    kb.inline_keyboard.append([
        types.InlineKeyboardButton(text="⬅️ Назад", callback_data="open_map")
    ])

    await callback.message.edit_text("\n".join(lines), reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("player_friend_profile:"))
async def callback_player_friend_profile(callback: types.CallbackQuery) -> None:
    try:
        _, target_id_str = callback.data.split(":", 1)
        target_user_id = int(target_id_str)
    except Exception:
        await callback.answer("Некорректный игрок.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    db = await get_db()
    cursor = await db.execute(
        """
        SELECT c.user_id, c.nickname, c.level, c.cash, c.bank, c.job, c.location, c.wanted_level,
               u.tg_id, u.username
        FROM characters c
        JOIN users u ON c.user_id = u.id
        WHERE c.user_id = ?
        LIMIT 1
        """,
        (target_user_id,),
    )
    target = await cursor.fetchone()
    if not target:
        await callback.answer("Игрок не найден.", show_alert=True)
        return

    text = (
        "<b>Профиль друга</b>\n"
        f"Ник: <code>{target['nickname']}</code>\n"
        f"Локация: {target['location']}\n"
        f"Уровень: {target['level']}\n"
        f"Наличные: ${target['cash']}\n"
        f"Банк: ${target['bank']}\n"
        f"Работа: {target['job']}\n"
        f"Уровень розыска: {target['wanted_level']}\n"
    )

    keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(text="💱 Предложить обмен", callback_data=f"trade_start_with:{target['user_id']}")],
            [types.InlineKeyboardButton(text="🗨️ Поздороваться", callback_data=f"player_greet:{target['user_id']}")],
            [types.InlineKeyboardButton(text="⬅️ Назад", callback_data="player_friends_list")],
        ]
    )

    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("trade_start_with:"))
async def callback_trade_start_with(callback: types.CallbackQuery, state: FSMContext) -> None:
    try:
        _, target_id_str = callback.data.split(":", 1)
        target_user_id = int(target_id_str)
    except Exception:
        await callback.answer("Ошибка данных.", show_alert=True)
        return

    # Получаем имя цели для отображения
    db = await get_db()
    cursor = await db.execute(
        "SELECT nickname FROM characters WHERE user_id = ?",
        (target_user_id,)
    )
    row = await cursor.fetchone()
    target_name = row["nickname"] if row else "игрок"

    # Запускаем процесс обмена, сразу переходим к выбору предметов
    from .trades import TradeState
    await state.set_state(TradeState.selecting_items)
    await state.update_data(target_user_id=target_user_id, target_name=target_name)

    user, character = await _get_user_and_character(callback.from_user)
    await callback.message.edit_text(
        f"💱 Обмен с {target_name}\n\n"
        f"Введи предметы для обмена в формате:\n"
        "Пистолет:1, Патроны:10\n\n"
        f"Наличные: ${character['cash']}\n\n"
        "После предметов — введи сумму денег (или 0).",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="❌ Отмена", callback_data="open_trades")]
        ])
    )
    await callback.answer()


@router.callback_query(F.data.startswith("player_friend:"))
async def callback_player_friend(callback: types.CallbackQuery) -> None:
    try:
        _, target_id_str = callback.data.split(":", 1)  # type: ignore[union-attr]
        target_user_id = int(target_id_str)
    except Exception:
        await callback.answer("Некорректный игрок.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    target = await _get_user_with_character_by_internal_id(target_user_id)
    if not target:
        await callback.answer("Игрок не найден.", show_alert=True)
        return

    if int(target["tg_id"]) == callback.from_user.id:
        await callback.answer("Нельзя добавить в друзья самого себя.", show_alert=True)
        return

    db = await get_db()
    # Проверим, не друзья ли уже
    cursor = await db.execute(
        "SELECT 1 FROM friends WHERE user_id = ? AND friend_user_id = ?",
        (user["id"], target_user_id)
    )
    if await cursor.fetchone():
        await callback.answer("Вы уже друзья.", show_alert=True)
        return

    # Проверим, не было ли уже запроса
    cursor = await db.execute(
        "SELECT id FROM friend_requests WHERE (from_user_id = ? AND to_user_id = ?) OR (from_user_id = ? AND to_user_id = ?) AND status = 'pending'",
        (user["id"], target_user_id, target_user_id, user["id"])
    )
    if await cursor.fetchone():
        await callback.answer("Запрос в друзья уже был отправлен.", show_alert=True)
        return

    # Создадим запрос
    await db.execute(
        "INSERT INTO friend_requests (from_user_id, to_user_id, status, created_at) VALUES (?, ?, 'pending', ?)",
        (user["id"], target_user_id, int(time.time()))
    )
    await db.commit()

    # Отправим уведомление
    try:
        await callback.message.bot.send_message(
            target["tg_id"],
            f"👥 Игрок {character['nickname']} предлагает дружбу!\n\n"
            "Принять запрос или отклонить?",
            reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
                [types.InlineKeyboardButton(text="✅ Принять", callback_data=f"friend_accept:{user['id']}")],
                [types.InlineKeyboardButton(text="❌ Отклонить", callback_data=f"friend_reject:{user['id']}")]
            ])
        )
    except Exception:
        pass

    await callback.answer("Запрос в друзья отправлен.")
