from aiogram import Router, types
from aiogram.filters import Command

from config import ADMIN_IDS
from database import get_db

router = Router()


def _is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


@router.message(Command("admin"))
async def cmd_admin(message: types.Message) -> None:
    if not _is_admin(message.from_user.id):
        await message.reply("У тебя нет доступа к админ-панели.")
        return

    text = (
        "<b>Админ-панель</b>\n"
        "Команды:\n"
        "/admin_stats — базовая статистика сервера\n"
        "/admin_give &lt;tg_id&gt; &lt;amount&gt; — выдать деньги на наличные"
    )
    await message.reply(text)


@router.message(Command("admin_stats"))
async def cmd_admin_stats(message: types.Message) -> None:
    if not _is_admin(message.from_user.id):
        await message.reply("Нет доступа.")
        return

    db = await get_db()

    cur = await db.execute("SELECT COUNT(*) AS c FROM users")
    users_row = await cur.fetchone()

    cur = await db.execute("SELECT COUNT(*) AS c FROM characters")
    chars_row = await cur.fetchone()

    cur = await db.execute("SELECT SUM(cash) AS sc, SUM(bank) AS sb FROM characters")
    money_row = await cur.fetchone()

    users_count = users_row["c"] or 0
    chars_count = chars_row["c"] or 0
    sum_cash = money_row["sc"] or 0
    sum_bank = money_row["sb"] or 0

    text = (
        "<b>Статистика сервера</b>\n"
        f"Пользователей: {users_count}\n"
        f"Персонажей: {chars_count}\n"
        f"Всего наличных: ${sum_cash}\n"
        f"Всего в банке: ${sum_bank}"
    )
    await message.reply(text)


@router.message(Command("admin_give"))
async def cmd_admin_give(message: types.Message) -> None:
    if not _is_admin(message.from_user.id):
        await message.reply("Нет доступа.")
        return

    parts = message.text.split()
    if len(parts) != 3:
        await message.reply("Использование: /admin_give &lt;tg_id&gt; &lt;amount&gt;")
        return

    try:
        target_tg_id = int(parts[1])
        amount = int(parts[2])
    except ValueError:
        await message.reply("tg_id и amount должны быть числами.")
        return

    if amount == 0:
        await message.reply("Сумма не может быть нулевой.")
        return

    db = await get_db()

    cur = await db.execute("SELECT id FROM users WHERE tg_id = ?", (target_tg_id,))
    user_row = await cur.fetchone()
    if not user_row:
        await message.reply("Пользователь с таким tg_id ещё не заходил в бота.")
        return

    user_id = user_row["id"]

    await db.execute("UPDATE characters SET cash = cash + ? WHERE user_id = ?", (amount, user_id))
    await db.commit()

    await message.reply(f"Выдано {amount} наличными пользователю tg_id={target_tg_id}.")
