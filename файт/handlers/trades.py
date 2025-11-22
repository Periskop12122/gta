from aiogram import Router, F, types
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message
import time
import json

from database import get_db, get_or_create_user, get_or_create_character, get_user_by_id_or_username
from .menu import create_main_menu_keyboard

router = Router()


class TradeState(StatesGroup):
    inviting = State()
    selecting_items = State()
    selecting_money = State()
    confirming = State()
    reviewing_offer = State()


async def _get_user_and_character(from_user: types.User):
    user = await get_or_create_user(from_user.id, from_user.username or from_user.full_name)
    character = await get_or_create_character(
        user_id=user["id"],
        nickname=from_user.username or from_user.full_name,
    )
    return user, character


def _trades_keyboard() -> types.InlineKeyboardMarkup:
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="💱 Предложить обмен", callback_data="trade_start"),
                types.InlineKeyboardButton(text="📋 Мои предложения", callback_data="trade_my_offers"),
            ],
            [
                types.InlineKeyboardButton(text="⬅️ В меню", callback_data="menu_main"),
            ],
        ],
    )


async def _build_trades_main_text(character) -> str:
    lines = [
        "<b>💱 Обмены между игроками</b>",
        f"Наличные: ${character['cash']} | Банк: ${character['bank']}",
        "",
        "Здесь ты можешь обмениваться предметами и деньгами с другими игроками.",
        "Создай предложение обмена и дождись подтверждения от другого игрока.",
    ]
    return "\n".join(lines)


async def _build_inventory_selection_text(user_id: int, character) -> str:
    db = await get_db()
    cursor = await db.execute(
        """
        SELECT i.id, i.name, i.type, COUNT(*) as cnt, i.price
        FROM user_items ui
        JOIN items i ON i.id = ui.item_id
        WHERE ui.user_id = ?
        GROUP BY i.id, i.name, i.type, i.price
        ORDER BY i.type, i.name
        """,
        (user_id,),
    )
    items = await cursor.fetchall()

    lines = [
        "<b>📦 Выбери предметы для обмена</b>",
        f"Наличные: ${character['cash']} | Банк: ${character['bank']}",
        "",
    ]

    if not items:
        lines.append("У тебя нет предметов для обмена.")
        return "\n".join(lines)

    lines.append("Доступные предметы:")
    for item in items:
        lines.append(f"• {item['name']} ({item['type']}) - {item['cnt']} шт. по ${item['price']}")

    lines.append("\nВведи предметы в формате: предмет1:количество, предмет2:количество")
    lines.append("Пример: Пистолет:1, Патроны:10")

    return "\n".join(lines)


def _inventory_selection_keyboard() -> types.InlineKeyboardMarkup:
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="💰 Добавить деньги", callback_data="trade_add_money"),
            ],
            [
                types.InlineKeyboardButton(text="✅ Продолжить", callback_data="trade_continue"),
                types.InlineKeyboardButton(text="❌ Отмена", callback_data="open_trades"),
            ],
        ],
    )


async def _build_trade_summary_text(character, items_text: str, money: int, target_name: str) -> str:
    lines = [
        f"<b>💱 Предложение обмена для {target_name}</b>",
        f"Наличные: ${character['cash']} | Банк: ${character['bank']}",
        "",
        "Ты предлагаешь:",
    ]

    if items_text:
        lines.append(f"Предметы: {items_text}")
    else:
        lines.append("Предметы: нет")

    lines.append(f"Деньги: ${money}")
    lines.append("")
    lines.append("Отправить это предложение?")

    return "\n".join(lines)


def _trade_confirm_keyboard() -> types.InlineKeyboardMarkup:
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [
                types.InlineKeyboardButton(text="✅ Отправить предложение", callback_data="trade_send_offer"),
                types.InlineKeyboardButton(text="❌ Отмена", callback_data="open_trades"),
            ],
        ],
    )


@router.message(Command("exchange"))
async def cmd_trade_start(message: types.Message, state: FSMContext) -> None:
    await message.answer("Напиши ник игрока, с которым хочешь обменяться:")
    await state.set_state(TradeState.inviting)


@router.message(F.text & ~F.command, TradeState.inviting)
async def handle_trade_target(message: types.Message, state: FSMContext) -> None:
    target_nickname = message.text.strip()
    if not target_nickname:
        await message.reply("Укажи ник игрока.")
        return

    user, character = await _get_user_and_character(message.from_user)
    db = await get_db()
    cursor = await db.execute(
        """
        SELECT c.user_id, c.nickname, c.location, u.tg_id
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
        await state.clear()
        return

    if target["location"] != character["location"]:
        await message.reply("Вы в разных локациях. Для обмена нужно быть в одном месте.")
        await state.clear()
        return

    if target["user_id"] == user["id"]:
        await message.reply("Нельзя обмениваться с самим собой.")
        await state.clear()
        return

    await state.update_data(target_user_id=target["user_id"], target_name=target["nickname"])
    await state.set_state(TradeState.selecting_items)

    text = await _build_inventory_selection_text(user["id"], character)
    await message.reply(text, reply_markup=_inventory_selection_keyboard())


@router.callback_query(F.data == "trade_start")
async def callback_trade_start(callback: types.CallbackQuery, state: FSMContext) -> None:
    await callback.message.edit_text("Напиши ник игрока, с которым хочешь обменяться:")
    await state.set_state(TradeState.inviting)
    await callback.answer()


@router.callback_query(F.data == "trade_continue")
async def callback_trade_continue(callback: types.CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    items_text = data.get("items_text", "")
    money = data.get("money", 0)
    target_name = data.get("target_name", "игрок")
    user, character = await _get_user_and_character(callback.from_user)

    await state.set_state(TradeState.confirming)
    text = await _build_trade_summary_text(character, items_text, money, target_name)
    kb = _trade_confirm_keyboard()
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "trade_add_money")
async def callback_trade_add_money(callback: types.CallbackQuery, state: FSMContext) -> None:
    await state.set_state(TradeState.selecting_money)
    user, character = await _get_user_and_character(callback.from_user)
    await callback.message.edit_text(
        f"<b>💰 Укажи сумму денег для обмена</b>\n\n"
        f"Твои наличные: ${character['cash']}\n\n"
        "Введи сумму (только число):",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="❌ Отмена", callback_data="open_trades")]
        ])
    )
    await callback.answer()


@router.message(TradeState.selecting_items)
async def handle_trade_items_input(message: types.Message, state: FSMContext) -> None:
    try:
        items_text = message.text.strip()
        if not items_text:
            await message.reply("Введи предметы в указанном формате.")
            return

        user, character = await _get_user_and_character(message.from_user)
        db = await get_db()

        items_dict = {}
        for item_part in items_text.split(','):
            item_part = item_part.strip()
            if ':' not in item_part:
                continue
            
            item_name, quantity_str = item_part.split(':', 1)
            item_name = item_name.strip()
            quantity = int(quantity_str.strip())

            if quantity <= 0:
                continue

            cursor = await db.execute(
                """
                SELECT i.id, i.name, COUNT(*) as cnt
                FROM user_items ui
                JOIN items i ON i.id = ui.item_id
                WHERE ui.user_id = ? AND i.name LIKE ?
                GROUP BY i.id, i.name
                """,
                (user["id"], f"%{item_name}%")
            )
            item_data = await cursor.fetchone()

            if not item_data or item_data["cnt"] < quantity:
                await message.reply(f"Недостаточно предмета '{item_name}' (есть {item_data['cnt'] if item_data else 0}, нужно {quantity})")
                return

            items_dict[str(item_data['id'])] = quantity  # JSON-ключ должен быть строкой

        if not items_dict:
            await message.reply("Не найдено корректных предметов.")
            return

        await state.update_data(items=items_dict, items_text=items_text)
        await state.set_state(TradeState.selecting_money)

        await message.reply(
            f"✅ Предметы добавлены: {items_text}\n\n"
            f"Теперь укажи сумму денег (0 если без денег):",
            reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
                [types.InlineKeyboardButton(text="💰 Пропустить деньги", callback_data="trade_skip_money")],
                [types.InlineKeyboardButton(text="❌ Отмена", callback_data="open_trades")]
            ])
        )

    except ValueError:
        await message.reply("Неверный формат. Используй: предмет1:количество, предмет2:количество")
    except Exception as e:
        await message.reply(f"Ошибка: {str(e)}")


@router.message(TradeState.selecting_money)
async def handle_trade_money_input(message: types.Message, state: FSMContext) -> None:
    try:
        money = int(message.text.strip())
        if money < 0:
            await message.reply("Сумма не может быть отрицательной.")
            return

        user, character = await _get_user_and_character(message.from_user)
        
        if money > character["cash"]:
            await message.reply(f"Недостаточно наличных! У тебя ${character['cash']}, нужно ${money}")
            return

        data = await state.get_data()
        items_text = data.get("items_text", "")
        target_name = data.get("target_name", "игрок")

        await state.update_data(money=money)
        await state.set_state(TradeState.confirming)

        text = await _build_trade_summary_text(character, items_text, money, target_name)
        kb = _trade_confirm_keyboard()

        await message.reply(text, reply_markup=kb)

    except ValueError:
        await message.reply("Введи корректное число.")
    except Exception as e:
        await message.reply(f"Ошибка: {str(e)}")


@router.callback_query(F.data == "trade_skip_money")
async def callback_trade_skip_money(callback: types.CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    items_text = data.get("items_text", "")
    target_name = data.get("target_name", "игрок")
    user, character = await _get_user_and_character(callback.from_user)

    await state.update_data(money=0)
    await state.set_state(TradeState.confirming)

    text = await _build_trade_summary_text(character, items_text, 0, target_name)
    kb = _trade_confirm_keyboard()

    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "trade_send_offer")
async def callback_trade_send_offer(callback: types.CallbackQuery, state: FSMContext) -> None:
    try:
        data = await state.get_data()
        target_user_id = data.get("target_user_id")
        items = data.get("items", {})
        money = data.get("money", 0)

        if not target_user_id:
            await callback.answer("Ошибка: игрок не выбран.", show_alert=True)
            return

        user, character = await _get_user_and_character(callback.from_user)
        db = await get_db()

        await db.execute(
            """
            INSERT INTO trade_offers (from_user_id, to_user_id, from_items, from_money, status, created_at)
            VALUES (?, ?, ?, ?, 'pending', ?)
            """,
            (user["id"], target_user_id, json.dumps(items), money, int(time.time()))
        )
        await db.commit()

        # Отправить уведомление второму игроку
        cursor = await db.execute("SELECT tg_id FROM users WHERE id = ?", (target_user_id,))
        tg_row = await cursor.fetchone()
        if tg_row:
            try:
                await callback.message.bot.send_message(
                    tg_row["tg_id"],
                    f"💱 Игрок {character['nickname']} предлагает тебе обмен.\n\n"
                    f"Предметы: {data.get('items_text', 'нет')}\n"
                    f"Деньги: ${money}\n\n"
                    "Хочешь посмотреть и ответить?",
                    reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
                        [types.InlineKeyboardButton(text="📋 Посмотреть предложение", callback_data=f"trade_review:{user['id']}")],
                        [types.InlineKeyboardButton(text="❌ Отклонить", callback_data=f"trade_reject:{user['id']}")]
                    ])
                )
            except Exception as notify_e:
                # Логируем, но не прерываем
                print(f"Failed to notify trade partner: {notify_e}")

        await callback.answer("Предложение обмена отправлено!", show_alert=False)
        
        text = await _build_trades_main_text(character)
        kb = _trades_keyboard()
        await callback.message.edit_text(text, reply_markup=kb)

    except Exception as e:
        await callback.answer(f"Ошибка при отправке: {str(e)}", show_alert=True)
    finally:
        await state.clear()


@router.callback_query(F.data.startswith("trade_review:"))
async def callback_trade_review(callback: types.CallbackQuery, state: FSMContext) -> None:
    try:
        _, from_user_id_str = callback.data.split(":", 1)
        from_user_id = int(from_user_id_str)
    except Exception:
        await callback.answer("Ошибка данных.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    db = await get_db()

    cursor = await db.execute(
        """
        SELECT to.*, u.username, u.full_name, c.nickname
        FROM trade_offers to
        LEFT JOIN users u ON to.from_user_id = u.id
        LEFT JOIN characters c ON to.from_user_id = c.user_id
        WHERE to.from_user_id = ? AND to.to_user_id = ? AND to.status = 'pending'
        ORDER BY to.created_at DESC
        LIMIT 1
        """,
        (from_user_id, user["id"])
    )
    offer = await cursor.fetchone()
    if not offer:
        await callback.answer("Предложение не найдено или уже неактуально.", show_alert=True)
        return

    from_name = offer["nickname"] or offer["username"] or offer["full_name"] or "Игрок"
    items = json.loads(offer["from_items"] or "{}")
    items_text = ", ".join([f"{k}:{v}" for k, v in items.items()]) if items else "нет"

    lines = [
        f"<b>💱 Предложение обмена от {from_name}</b>",
        f"Наличные: ${character['cash']} | Банк: ${character['bank']}",
        "",
        "Он предлагает:",
        f"Предметы: {items_text}",
        f"Деньги: ${offer['from_money']}",
        "",
        "Ты можешь добавить свои предметы/деньги и подтвердить.",
    ]
    text = "\n".join(lines)

    await state.set_state(TradeState.reviewing_offer)
    await state.update_data(offer_id=offer["id"], from_user_id=from_user_id)

    kb = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="📦 Добавить свои предметы/деньги", callback_data="trade_add_my_side")],
        [types.InlineKeyboardButton(text="✅ Принять как есть", callback_data="trade_accept_as_is")],
        [types.InlineKeyboardButton(text="❌ Отклонить", callback_data="trade_reject_offer")],
    ])
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("trade_reject:"))
async def callback_trade_reject(callback: types.CallbackQuery) -> None:
    try:
        _, from_user_id_str = callback.data.split(":", 1)
        from_user_id = int(from_user_id_str)
    except Exception:
        await callback.answer("Ошибка данных.", show_alert=True)
        return

    user, _ = await _get_user_and_character(callback.from_user)
    db = await get_db()
    await db.execute(
        "UPDATE trade_offers SET status = 'rejected' WHERE from_user_id = ? AND to_user_id = ? AND status = 'pending'",
        (from_user_id, user["id"])
    )
    await db.commit()

    await callback.answer("Ты отклонил предложение обмена.", show_alert=True)
    await callback.message.edit_text(
        "💱 Предложение обмена отклонено.",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="⬅️ В меню", callback_data="menu_main")]
        ])
    )


@router.callback_query(F.data == "trade_add_my_side")
async def callback_trade_add_my_side(callback: types.CallbackQuery, state: FSMContext) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    text = await _build_inventory_selection_text(user["id"], character)
    await callback.message.edit_text(text, reply_markup=_inventory_selection_keyboard())
    await callback.answer()


@router.callback_query(F.data == "trade_accept_as_is")
async def callback_trade_accept_as_is(callback: types.CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    offer_id = data.get("offer_id")
    if not offer_id:
        await callback.answer("Ошибка предложения.", show_alert=True)
        return

    user, character = await _get_user_and_character(callback.from_user)
    db = await get_db()

    cursor = await db.execute(
        "SELECT * FROM trade_offers WHERE id = ? AND status = 'pending'",
        (offer_id,)
    )
    offer = await cursor.fetchone()
    if not offer:
        await callback.answer("Предложение не найдено.", show_alert=True)
        return

    # Проверка денег у принимающего
    if character["cash"] < 0:
        await callback.answer("Недостаточно денег.", show_alert=True)
        return

    # Обмен: передача предметов и денег
    try:
        await db.execute("BEGIN TRANSACTION")
        # Деньги от отправителя к получателю
        await db.execute(
            "UPDATE characters SET cash = cash - ? WHERE user_id = ?",
            (offer["from_money"], offer["from_user_id"])
        )
        await db.execute(
            "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
            (offer["from_money"], user["id"])
        )
        # Предметы от отправителя к получателю
        from_items = json.loads(offer["from_items"] or "{}")
        for item_id_str, qty in from_items.items():
            item_id = int(item_id_str)
            # Удалить у отправителя
            for _ in range(qty):
                cursor = await db.execute(
                    "SELECT id FROM user_items WHERE user_id = ? AND item_id = ? LIMIT 1",
                    (offer["from_user_id"], item_id)
                )
                ui = await cursor.fetchone()
                if ui:
                    await db.execute("DELETE FROM user_items WHERE id = ?", (ui["id"],))
                    await db.execute(
                        "INSERT INTO user_items (user_id, item_id) VALUES (?, ?)",
                        (user["id"], item_id)
                    )
        # Статус
        await db.execute(
            "UPDATE trade_offers SET status = 'accepted' WHERE id = ?",
            (offer_id,)
        )
        await db.commit()
    except Exception:
        await db.rollback()
        await callback.answer("Ошибка при выполнении обмена.", show_alert=True)
        return

    await callback.answer("Обмен успешно завершён!", show_alert=True)
    await callback.message.edit_text(
        "💱 Обмен успешно завершён!",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="⬅️ В меню", callback_data="menu_main")]
        ])
    )
    await state.clear()


@router.callback_query(F.data == "trade_reject_offer")
async def callback_trade_reject_offer(callback: types.CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    offer_id = data.get("offer_id")
    if not offer_id:
        await callback.answer("Ошибка предложения.", show_alert=True)
        return

    user, _ = await _get_user_and_character(callback.from_user)
    db = await get_db()
    await db.execute(
        "UPDATE trade_offers SET status = 'rejected' WHERE id = ?",
        (offer_id,)
    )
    await db.commit()

    await callback.answer("Ты отклонил предложение обмена.", show_alert=True)
    await callback.message.edit_text(
        "💱 Предложение обмена отклонено.",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="⬅️ В меню", callback_data="menu_main")]
        ])
    )
    await state.clear()


@router.callback_query(F.data == "open_trades")
async def callback_open_trades(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    text = await _build_trades_main_text(character)
    await callback.message.edit_text(text, reply_markup=_trades_keyboard())
    await callback.answer()


@router.callback_query(F.data == "trade_my_offers")
async def callback_trade_my_offers(callback: types.CallbackQuery) -> None:
    user, character = await _get_user_and_character(callback.from_user)
    db = await get_db()

    cursor = await db.execute(
        """
        SELECT to.*, u.username, u.full_name
        FROM trade_offers to
        LEFT JOIN users u ON to.to_user_id = u.id
        WHERE to.from_user_id = ? OR to.to_user_id = ?
        ORDER BY to.created_at DESC
        """,
        (user["id"], user["id"])
    )
    offers = await cursor.fetchall()

    lines = [
        "<b>📋 Мои предложения обмена</b>",
        f"Наличные: ${character['cash']} | Банк: ${character['bank']}",
        "",
    ]

    if not offers:
        lines.append("У тебя нет предложений обмена.")
    else:
        for offer in offers:
            target_name = offer["username"] or offer["full_name"] or "Неизвестно"
            direction = "Исходящее" if offer["from_user_id"] == user["id"] else "Входящее"
            status_emoji = {"pending": "⏳", "accepted": "✅", "rejected": "❌", "cancelled": "❌"}.get(offer["status"], "❓")
            
            lines.append(f"{status_emoji} {direction} для {target_name}: {offer['from_items']} + ${offer['from_money']} ({offer['status']})")

    lines.append("\n📝 В разработке: принятие/отклонение предложений")

    kb = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="⬅️ Назад", callback_data="open_trades")]
    ])

    await callback.message.edit_text("\n".join(lines), reply_markup=kb)
    await callback.answer()
