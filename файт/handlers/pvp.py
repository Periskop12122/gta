import time
import random

from aiogram import Router, types
from aiogram.filters import Command

from database import (
    get_db,
    get_or_create_user,
    get_or_create_character,
    get_or_create_pvp,
)

router = Router()


ROB_COOLDOWN = 180
FIGHT_COOLDOWN = 120


# соответствие оружия и патронов
WEAPON_AMMO_MAP = {
    "weapon_pistol": "ammo_pistol",
    "weapon_rifle": "ammo_rifle",
    "weapon_shotgun": "ammo_shotgun",
}


async def _get_all(user_obj: types.User):
    user = await get_or_create_user(user_obj.id, user_obj.username or user_obj.full_name)
    character = await get_or_create_character(
        user_id=user["id"],
        nickname=user_obj.username or user_obj.full_name,
    )
    pvp = await get_or_create_pvp(user["id"])
    return user, character, pvp


async def _check_jail(character) -> int:
    now_ts = int(time.time())
    jail_left = max(0, int(character["jail_until"]) - now_ts)
    return jail_left


async def _get_weapon_bonus_and_consume_ammo(db, user_id: int) -> int:
    """Вернуть бонус к силе от оружия, если есть патроны, и потратить 1 пачку патронов."""
    cursor = await db.execute(
        """
        SELECT ui.id as user_item_id, i.code, i.power
        FROM user_items ui
        JOIN items i ON i.id = ui.item_id
        WHERE ui.user_id = ? AND i.type = 'weapon'
        """,
        (user_id,),
    )
    weapons = await cursor.fetchall()
    if not weapons:
        return 0

    # выбираем самое сильное оружие
    best_weapon = max(weapons, key=lambda w: int(w["power"]))
    weapon_code = best_weapon["code"]
    weapon_power = int(best_weapon["power"])

    ammo_code = WEAPON_AMMO_MAP.get(weapon_code)
    if not ammo_code:
        return 0

    # проверяем наличие патронов
    cursor = await db.execute(
        """
        SELECT ui.id
        FROM user_items ui
        JOIN items i ON i.id = ui.item_id
        WHERE ui.user_id = ? AND i.code = ?
        LIMIT 1
        """,
        (user_id, ammo_code),
    )
    ammo_row = await cursor.fetchone()
    if not ammo_row:
        return 0

    # тратим одну пачку патронов
    await db.execute("DELETE FROM user_items WHERE id = ?", (ammo_row["id"],))

    # бонус к силе равен power оружия
    return weapon_power


@router.message(Command("rob"))
async def cmd_rob(message: types.Message) -> None:
    if not message.reply_to_message:
        await message.reply("Ответь командой /rob на сообщение игрока, которого хочешь ограбить.")
        return

    attacker, attacker_char, attacker_pvp = await _get_all(message.from_user)
    jail_left = await _check_jail(attacker_char)
    if jail_left > 0:
        await message.reply("Ты в тюрьме и не можешь совершать ограбления.")
        return

    now_ts = int(time.time())
    last_rob_ts = int(attacker_pvp["last_rob_ts"])
    if now_ts - last_rob_ts < ROB_COOLDOWN:
        left = ROB_COOLDOWN - (now_ts - last_rob_ts)
        await message.reply(f"Ограбление будет доступно через {left} с.")
        return

    target_user_obj = message.reply_to_message.from_user
    if target_user_obj.id == message.from_user.id:
        await message.reply("Нельзя ограбить самого себя.")
        return

    db = await get_db()

    target_user = await get_or_create_user(target_user_obj.id, target_user_obj.username or target_user_obj.full_name)
    cursor = await db.execute("SELECT * FROM characters WHERE user_id = ?", (target_user["id"],))
    target_char = await cursor.fetchone()
    if not target_char:
        await message.reply("У цели ещё нет персонажа.")
        return

    if int(target_char["cash"]) <= 0:
        await message.reply("У цели нет наличных денег для ограбления.")
        return

    # шанс успеха зависит от уровня атакующего и жертвы
    atk_level = int(attacker_char["level"])
    tgt_level = int(target_char["level"])
    base_chance = 0.5 + (atk_level - tgt_level) * 0.02
    success_chance = max(0.2, min(0.8, base_chance))

    success = random.random() < success_chance

    await db.execute(
        "UPDATE user_pvp SET last_rob_ts = ? WHERE user_id = ?",
        (now_ts, attacker["id"]),
    )

    if success:
        max_steal = max(100, int(target_char["cash"]) // 3)
        amount = random.randint(50, max_steal)

        await db.execute(
            "UPDATE characters SET cash = cash - ? WHERE user_id = ?",
            (amount, target_user["id"]),
        )
        await db.execute(
            "UPDATE characters SET cash = cash + ?, wanted_level = wanted_level + 1 WHERE user_id = ?",
            (amount, attacker["id"]),
        )

        text = (
            f"Ты ограбил {target_user_obj.mention_html()} и забрал ${amount}.\n"
            "Твой уровень розыска вырос."
        )
    else:
        jail_duration = 240
        await db.execute(
            "UPDATE characters SET jail_until = ?, wanted_level = wanted_level + 1 WHERE user_id = ?",
            (now_ts + jail_duration, attacker["id"]),
        )

        text = (
            "Ограбление провалилось. Полиция тебя поймала, "
            f"ты отправлен в тюрьму на {jail_duration // 60} мин."
        )

    await db.commit()

    await message.reply(text)


@router.message(Command("fight"))
async def cmd_fight(message: types.Message) -> None:
    if not message.reply_to_message:
        await message.reply("Ответь командой /fight на сообщение игрока, с которым хочешь подраться.")
        return

    attacker, attacker_char, attacker_pvp = await _get_all(message.from_user)
    jail_left = await _check_jail(attacker_char)
    if jail_left > 0:
        await message.reply("Ты в тюрьме и не можешь участвовать в драках.")
        return

    now_ts = int(time.time())
    last_fight_ts = int(attacker_pvp["last_fight_ts"])
    if now_ts - last_fight_ts < FIGHT_COOLDOWN:
        left = FIGHT_COOLDOWN - (now_ts - last_fight_ts)
        await message.reply(f"Драка будет доступна через {left} с.")
        return

    target_user_obj = message.reply_to_message.from_user
    if target_user_obj.id == message.from_user.id:
        await message.reply("Нельзя драться с самим собой.")
        return

    db = await get_db()

    target_user = await get_or_create_user(target_user_obj.id, target_user_obj.username or target_user_obj.full_name)
    cursor = await db.execute("SELECT * FROM characters WHERE user_id = ?", (target_user["id"],))
    target_char = await cursor.fetchone()
    if not target_char:
        await message.reply("У цели ещё нет персонажа.")
        return

    # бонус от оружия, если есть патроны
    weapon_bonus = await _get_weapon_bonus_and_consume_ammo(db, attacker["id"])

    # базовая сила — уровень + случайный бонус + оружие (если есть)
    atk_power = int(attacker_char["level"]) + random.randint(0, 10) + weapon_bonus
    tgt_power = int(target_char["level"]) + random.randint(0, 10)

    result_text = ""

    await db.execute(
        "UPDATE user_pvp SET last_fight_ts = ? WHERE user_id = ?",
        (now_ts, attacker["id"]),
    )

    money_delta_attacker = 0
    money_delta_target = 0

    weapon_note = ""
    if weapon_bonus > 0:
        weapon_note = "\nТвоё оружие сработало, потрачена пачка патронов."

    if atk_power > tgt_power:
        # нападающий победил
        reward = random.randint(100, 400)
        money_delta_attacker += reward
        money_delta_target -= min(reward, int(target_char["cash"]))

        await db.execute(
            "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
            (money_delta_attacker, attacker["id"]),
        )
        await db.execute(
            "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
            (money_delta_target, target_user["id"]),
        )

        await db.execute(
            "UPDATE characters SET wanted_level = wanted_level + 1 WHERE user_id = ?",
            (attacker["id"],),
        )

        result_text = (
            f"Ты победил {target_user_obj.mention_html()} в драке и забрал часть его денег.\n"
            "Твой уровень розыска вырос."
        )
    else:
        # защита победила
        fine = random.randint(50, 200)
        money_delta_attacker -= min(fine, int(attacker_char["cash"]))
        money_delta_target += fine

        await db.execute(
            "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
            (money_delta_attacker, attacker["id"]),
        )
        await db.execute(
            "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
            (money_delta_target, target_user["id"]),
        )

        result_text = (
            f"Ты проиграл драку против {target_user_obj.mention_html()} и потерял часть денег."
        )

    await db.commit()

    await message.reply(result_text + weapon_note)
