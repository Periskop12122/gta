import aiosqlite
import time
from typing import Optional

DB_PATH = "gta_rp.db"

_db: Optional[aiosqlite.Connection] = None


async def get_db() -> aiosqlite.Connection:
    global _db
    if _db is None:
        _db = await aiosqlite.connect(DB_PATH)
        _db.row_factory = aiosqlite.Row
    return _db


async def init_db() -> None:
    db = await get_db()
    await db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_id INTEGER NOT NULL UNIQUE,
            username TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS characters (
            user_id INTEGER PRIMARY KEY,
            nickname TEXT,
            level INTEGER DEFAULT 1,
            exp INTEGER DEFAULT 0,
            cash INTEGER DEFAULT 0,
            bank INTEGER DEFAULT 0,
            job TEXT DEFAULT 'безработный',
            location TEXT DEFAULT 'Центр',
            wanted_level INTEGER DEFAULT 0,
            stamina INTEGER DEFAULT 100,
            last_work_ts INTEGER DEFAULT 0,
            last_crime_ts INTEGER DEFAULT 0,
            last_casino_ts INTEGER DEFAULT 0,
            jail_until INTEGER DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            rarity TEXT DEFAULT 'common',
            price INTEGER DEFAULT 0,
            power INTEGER DEFAULT 0,
            image_url TEXT,
            description TEXT
        );

        CREATE TABLE IF NOT EXISTS user_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            item_id INTEGER NOT NULL,
            equipped INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS user_progress (
            user_id INTEGER PRIMARY KEY,
            last_daily_ts INTEGER DEFAULT 0,
            last_level_case_level INTEGER DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        
        INSERT OR IGNORE INTO items (code, name, type, rarity, price, power, image_url, description) VALUES
            ('weapon_pistol', 'Пистолет', 'weapon', 'common', 1500, 10, NULL, 'Базовое оружие для самообороны.'),
            ('weapon_rifle', 'Штурмовая винтовка', 'weapon', 'rare', 8000, 30, NULL, 'Серьёзный аргумент в любой перестрелке.'),
            ('weapon_shotgun', 'Дробовик', 'weapon', 'rare', 6000, 25, NULL, 'Близкая дистанция — твоя стихия.'),
            ('car_sedan', 'Седан', 'car', 'common', 5000, 0, NULL, 'Обычная городская машина.'),
            ('car_sport', 'Спортивная тачка', 'car', 'epic', 25000, 0, NULL, 'Быстрая и громкая, как твоя жизнь.'),
            ('car_suv', 'Внедорожник', 'car', 'rare', 15000, 0, NULL, 'Для плохих дорог и дел.'),
            ('house_small', 'Маленький дом', 'house', 'common', 20000, 0, NULL, 'Скромное, но своё жильё.'),
            ('house_penthouse', 'Пентхаус', 'house', 'legendary', 100000, 0, NULL, 'Вид на весь город и своя крыша над головой.'),
            ('gift_teddy', 'Плюшевый медведь', 'gift', 'rare', 0, 0, NULL, 'Милый подарок для особенных людей.'),
            ('gift_ring', 'Золотое кольцо', 'gift', 'epic', 0, 0, NULL, 'То самое кольцо для предложений и не только.'),
            ('gift_chocolate', 'Шоколадная коробка', 'gift', 'common', 0, 0, NULL, 'Классика романтики.'),
            ('gift_rose', 'Алые розы', 'gift', 'common', 0, 0, NULL, 'Символ страсти и любви.'),
            ('gift_perfume', 'Духи премиум', 'gift', 'rare', 0, 0, NULL, 'Аромат статуса.'),
            ('gift_watch', 'Швейцарские часы', 'gift', 'epic', 0, 0, NULL, 'Точность и роскошь.'),
            ('gift_necklace', 'Золотая цепочка', 'gift', 'rare', 0, 0, NULL, 'Блеск для шеи.'),
            ('gift_bracelet', 'Браслет из титана', 'gift', 'epic', 0, 0, NULL, 'Современный стиль.'),
            ('gift_diamond', 'Бриллиант', 'gift', 'legendary', 0, 0, NULL, 'Вечный камень.'),
            ('gift_wine', 'Вино премиум', 'gift', 'rare', 0, 0, NULL, 'Изысканный вкус.'),
            ('gift_cigar', 'Сигары Куба', 'gift', 'rare', 0, 0, NULL, 'Привкус роскоши.'),
            ('gift_ipad', 'iPad Pro', 'gift', 'epic', 0, 0, NULL, 'Технологии для элиты.'),
            ('gift_ps5', 'PlayStation 5', 'gift', 'rare', 0, 0, NULL, 'Игровая станция.'),
            ('gift_vr', 'VR-шлем', 'gift', 'epic', 0, 0, NULL, 'Виртуальная реальность.'),
            ('gift_drone', 'Квадрокоптер', 'gift', 'rare', 0, 0, NULL, 'Взгляд с высоты.'),
            ('gift_guitar', 'Электрогитара', 'gift', 'rare', 0, 0, NULL, 'Музыка души.'),
            ('gift_piano', 'Рояль', 'gift', 'legendary', 0, 0, NULL, 'Король инструментов.'),
            ('gift_art', 'Картина художника', 'gift', 'epic', 0, 0, NULL, 'Шедевр на стене.'),
            ('gift_sculpture', 'Мраморная скульптура', 'gift', 'legendary', 0, 0, NULL, 'Искусство в камне.'),
            ('gift_vintage_car', 'Винтажная машина', 'gift', 'mythic', 0, 0, NULL, 'Легенда на колёсах.'),
            ('gift_yacht', 'Яхта', 'gift', 'mythic', 0, 0, NULL, 'Свобода в море.'),
            ('gift_helicopter', 'Частный вертолёт', 'gift', 'mythic', 0, 0, NULL, 'Небо — не предел.'),
            ('gift_jet', 'Частный самолёт', 'gift', 'mythic', 0, 0, NULL, 'Бизнес на высоте.'),
            ('gift_island', 'Остров', 'gift', 'mythic', 0, 0, NULL, 'Личный рай.'),
            ('gift_gold_bar', 'Золотой слиток', 'gift', 'legendary', 0, 0, NULL, 'Инвестиция в блеск.'),
            ('gift_platinum', 'Платиновая карта', 'gift', 'epic', 0, 0, NULL, 'Безлимитный доступ.'),
            ('gift_crypto', 'Крипто-кошелёк', 'gift', 'rare', 0, 0, NULL, 'Цифровые активы.'),
            ('gift_stock', 'Акции Google', 'gift', 'epic', 0, 0, NULL, 'Доля в будущем.'),
            ('gift_bond', 'Гособлигации', 'gift', 'rare', 0, 0, NULL, 'Надёжные вложения.'),
            ('gift_vip_card', 'VIP-карта клуба', 'gift', 'epic', 0, 0, NULL, 'Доступ в элиту.'),
            ('gift_concert', 'Билеты на концерт', 'gift', 'rare', 0, 0, NULL, 'Музыкальное событие.'),
            ('gift_sports', 'Сезонный абонемент', 'gift', 'rare', 0, 0, NULL, 'Спорт круглый год.'),
            ('gift_spa', 'СПА-путёвка', 'gift', 'rare', 0, 0, NULL, 'Расслабление роскоши.'),
            ('gift_travel', 'Путешествие в Дубай', 'gift', 'epic', 0, 0, NULL, 'Оазис роскоши.'),
            ('gift_safari', 'Сафари в Африке', 'gift', 'epic', 0, 0, NULL, 'Природа и адреналин.'),
            ('gift_ski', 'Горнолыжный курорт', 'gift', 'epic', 0, 0, NULL, 'Снег и скорость.'),
            ('gift_dive', 'Дайвинг-тур', 'gift', 'rare', 0, 0, NULL, 'Подводный мир.'),
            ('gift_race', 'Заезд на болиде', 'gift', 'epic', 0, 0, NULL, 'Формула-1.'),
            ('gift_shooting', 'Стрельба из оружия', 'gift', 'rare', 0, 0, NULL, 'Адреналин и точность.'),
            ('gift_tank', 'Танк Т-34', 'gift', 'mythic', 0, 0, NULL, 'Броня и мощь.'),
            ('gift_submarine', 'Мини-субмарина', 'gift', 'mythic', 0, 0, NULL, 'Глубины под контролем.'),
            ('gift_rocket', 'Запуск ракеты', 'gift', 'mythic', 0, 0, NULL, 'Космический тур.'),
            ('gift_castle', 'Замок в Европе', 'gift', 'mythic', 0, 0, NULL, 'Средневековая роскошь.'),
            ('gift_mansion', 'Особняк в Беверли-Хиллз', 'gift', 'mythic', 0, 0, NULL, 'Американская мечта.'),
            ('gift_penthouse_moscow', 'Пентхаус в Москве', 'gift', 'legendary', 0, 0, NULL, 'Статус в центре.'),
            ('gift_ferrari_key', 'Ключи от Ferrari', 'gift', 'legendary', 0, 0, NULL, 'Итальянская страсть.'),
            ('gift_rolex', 'Rolex Daytona', 'gift', 'legendary', 0, 0, NULL, 'Время — деньги.'),
            ('gift_kohinoor', 'Кохинур', 'gift', 'mythic', 0, 0, NULL, 'Легендарный бриллиант.'),
            ('gift_crown', 'Корона монарха', 'gift', 'mythic', 0, 0, NULL, 'Символ власти.'),
            ('gift_nuke', 'Ядерная боеголовка', 'gift', 'mythic', 0, 0, NULL, 'Максимальный рычаг давления.'),
            ('gift_bank', 'Собственный банк', 'gift', 'mythic', 0, 0, NULL, 'Финансовая империя.'),
            -- дополнительные машины
            ('car_bmw_m5', 'BMW M5', 'car', 'rare', 30000, 0, NULL, 'Быстрый седан бизнес-класса.'),
            ('car_mercedes_amg', 'Mercedes-AMG GT', 'car', 'epic', 45000, 0, NULL, 'Купе с мощным двигателем.'),
            ('car_audi_r8', 'Audi R8', 'car', 'epic', 55000, 0, NULL, 'Спортивный автомобиль премиум-класса.'),
            ('car_lambo', 'Lamborghini Aventador', 'car', 'legendary', 90000, 0, NULL, 'Икона суперкаров.'),
            ('car_ferrari', 'Ferrari 488', 'car', 'legendary', 95000, 0, NULL, 'Красный монстр скорости.'),
            ('car_porsche_911', 'Porsche 911', 'car', 'epic', 60000, 0, NULL, 'Классика немецкого спорта.'),
            ('car_nissan_gtr', 'Nissan GT-R', 'car', 'epic', 50000, 0, NULL, 'Японский суперкар для стрит-гонок.'),
            ('car_toyota_supra', 'Toyota Supra', 'car', 'rare', 28000, 0, NULL, 'Легенда дрифта.'),
            ('car_tesla_models', 'Tesla Model S', 'car', 'epic', 70000, 0, NULL, 'Электрический бизнес-седан.'),
            ('car_bugatti', 'Bugatti Chiron', 'car', 'legendary', 150000, 0, NULL, 'Гиперкар для самых богатых.'),
            -- дополнительные дома
            ('house_apartment_center', 'Квартира в центре', 'house', 'rare', 50000, 0, NULL, 'Уютная квартира в центре города.'),
            ('house_villa_hills', 'Вилла в горах', 'house', 'epic', 250000, 0, NULL, 'Закрытая вилла с видом на весь город.'),
            ('house_beach', 'Дом у океана', 'house', 'legendary', 500000, 0, NULL, 'Роскошный дом у самой воды.'),
            ('house_ghetto_room', 'Комната в общаге гетто', 'house', 'common', 22000, 0, NULL, 'Самый бюджетный вариант жилья.'),
            ('house_ghetto_hostel', 'Хостел в гетто', 'house', 'common', 25000, 0, NULL, 'Дешёвое жильё в неблагополучном районе.'),
            ('house_ghetto_motel', 'Мотель на окраине', 'house', 'common', 30000, 0, NULL, 'Сомнительное, но своё место.'),
            ('house_ghetto_old', 'Старая квартира в гетто', 'house', 'rare', 40000, 0, NULL, 'Старая многоэтажка с проблемными соседями.'),
            ('house_ghetto_garage', 'Гараж с матрасом', 'house', 'common', 20000, 0, NULL, 'Минимальный комфорт и максимальная экономия.'),
            ('house_center_studio', 'Студия в центре', 'house', 'rare', 80000, 0, NULL, 'Небольшая студия в центре Лос-Сантос.'),
            ('house_center_small', 'Небольшая квартира в центре', 'house', 'rare', 100000, 0, NULL, 'Уютная квартира рядом с деловым районом.'),
            ('house_center_loft', 'Лофт в бизнес-центре', 'house', 'epic', 150000, 0, NULL, 'Современный лофт для деловых жителей.'),
            ('house_center_duplex', 'Двухуровневая квартира', 'house', 'epic', 180000, 0, NULL, 'Просторное жильё в хорошем районе.'),
            ('house_beach_apartment', 'Апартаменты у пляжа', 'house', 'epic', 220000, 0, NULL, 'Квартира с видом на океан.'),
            ('house_beach_bungalow', 'Бунгало на пляже', 'house', 'epic', 300000, 0, NULL, 'Дом прямо на песке у воды.'),
            ('house_beach_townhouse', 'Таунхаус у океана', 'house', 'legendary', 380000, 0, NULL, 'Закрытый комплекс у самой воды.'),
            ('house_elite_villa', 'Элитная вилла в холмах', 'house', 'legendary', 450000, 0, NULL, 'Закрытая территория и охрана.'),
            ('house_elite_penthouse_deluxe', 'Пентхаус Deluxe', 'house', 'legendary', 600000, 0, NULL, 'Панорамный вид на весь город.'),
            ('house_elite_mansion', 'Особняк элитного района', 'house', 'mythic', 800000, 0, NULL, 'Максимальная роскошь и безопасность.'),
            -- патроны
            ('ammo_pistol', 'Патроны для пистолета', 'ammo', 'common', 300, 0, NULL, 'Небольшая пачка патронов для пистолета.'),
            ('ammo_rifle', 'Патроны для винтовки', 'ammo', 'common', 600, 0, NULL, 'Пачка патронов для штурмовой винтовки.'),
            ('ammo_shotgun', 'Патроны для дробовика', 'ammo', 'common', 500, 0, NULL, 'Набор патронов для дробовика.'),
            -- кейсы
            ('case_money', 'Кейс с деньгами', 'case', 'rare', 5000, 0, NULL, 'Кейс с рандомной суммой денег.'),
            ('case_gift', 'Кейс с подарками', 'case', 'epic', 7000, 0, NULL, 'Кейс с эксклюзивными подарками.'),
            ('case_car', 'Кейс с машинами', 'case', 'legendary', 15000, 0, NULL, 'Кейс с шансом выбить крутую тачку.');

        CREATE TABLE IF NOT EXISTS user_crime (
            user_id INTEGER PRIMARY KEY,
            crime_actions INTEGER DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS user_jobs (
            user_id INTEGER PRIMARY KEY,
            last_loader_ts INTEGER DEFAULT 0,
            loader_runs_left INTEGER DEFAULT 0,
            loader_total_value INTEGER DEFAULT 0,
            last_taxi_ts INTEGER DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS taxi_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            passenger_user_id INTEGER NOT NULL,
            driver_user_id INTEGER,
            status TEXT NOT NULL DEFAULT 'new',
            created_ts INTEGER DEFAULT 0,
            accepted_ts INTEGER DEFAULT 0,
            price INTEGER DEFAULT 0,
            FOREIGN KEY (passenger_user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (driver_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS user_pvp (
            user_id INTEGER PRIMARY KEY,
            last_rob_ts INTEGER DEFAULT 0,
            last_fight_ts INTEGER DEFAULT 0,
            last_police_patrol_ts INTEGER DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS black_market_listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            seller_user_id INTEGER NOT NULL,
            item_id INTEGER NOT NULL,
            user_item_id INTEGER NOT NULL,
            price INTEGER NOT NULL,
            status TEXT DEFAULT 'active',
            created_ts INTEGER DEFAULT 0,
            FOREIGN KEY (seller_user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
            FOREIGN KEY (user_item_id) REFERENCES user_items(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS trade_offers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_user_id INTEGER NOT NULL,
            to_user_id INTEGER NOT NULL,
            from_items TEXT DEFAULT '{}',
            from_money INTEGER DEFAULT 0,
            to_items TEXT DEFAULT '{}',
            to_money INTEGER DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at INTEGER NOT NULL,
            FOREIGN KEY (from_user_id) REFERENCES users (id),
            FOREIGN KEY (to_user_id) REFERENCES users (id)
        );

        CREATE TABLE IF NOT EXISTS friend_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_user_id INTEGER NOT NULL,
            to_user_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at INTEGER NOT NULL,
            UNIQUE(from_user_id, to_user_id),
            FOREIGN KEY (from_user_id) REFERENCES users (id),
            FOREIGN KEY (to_user_id) REFERENCES users (id)
        );

        CREATE TABLE IF NOT EXISTS friends (
            user_id INTEGER NOT NULL,
            friend_user_id INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            PRIMARY KEY (user_id, friend_user_id),
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (friend_user_id) REFERENCES users (id)
        );
        """
    )
    await db.commit()

    # Нормализуем старые локации, если кто-то ещё в 'Лос-Сантос'
    await db.execute(
        "UPDATE characters SET location = 'Центр' WHERE location = 'Лос-Сантос'",
    )
    await db.commit()


async def get_or_create_user(tg_id: int, username: Optional[str]) -> aiosqlite.Row:
    db = await get_db()
    cursor = await db.execute("SELECT * FROM users WHERE tg_id = ?", (tg_id,))
    user = await cursor.fetchone()
    if user:
        return user

    await db.execute(
        "INSERT INTO users (tg_id, username) VALUES (?, ?)",
        (tg_id, username),
    )
    await db.commit()

    cursor = await db.execute("SELECT * FROM users WHERE tg_id = ?", (tg_id,))
    return await cursor.fetchone()


async def get_user_by_id_or_username(user_id: Optional[int] = None, username: Optional[str] = None) -> Optional[aiosqlite.Row]:
    db = await get_db()
    
    if user_id:
        cursor = await db.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    elif username:
        cursor = await db.execute("SELECT * FROM users WHERE username = ?", (username,))
    else:
        return None
    
    return await cursor.fetchone()


async def get_or_create_character(user_id: int, nickname: str) -> aiosqlite.Row:
    db = await get_db()
    cursor = await db.execute("SELECT * FROM characters WHERE user_id = ?", (user_id,))
    character = await cursor.fetchone()
    if character:
        return character

    await db.execute(
        "INSERT INTO characters (user_id, nickname) VALUES (?, ?)",
        (user_id, nickname),
    )
    await db.commit()

    cursor = await db.execute("SELECT * FROM characters WHERE user_id = ?", (user_id,))
    return await cursor.fetchone()


async def get_or_create_progress(user_id: int) -> aiosqlite.Row:
    db = await get_db()
    cursor = await db.execute("SELECT * FROM user_progress WHERE user_id = ?", (user_id,))
    row = await cursor.fetchone()
    if row:
        return row

    await db.execute(
        "INSERT INTO user_progress (user_id) VALUES (?)",
        (user_id,),
    )
    await db.commit()

    cursor = await db.execute("SELECT * FROM user_progress WHERE user_id = ?", (user_id,))
    return await cursor.fetchone()


async def get_or_create_pvp(user_id: int) -> aiosqlite.Row:
    db = await get_db()
    cursor = await db.execute("SELECT * FROM user_pvp WHERE user_id = ?", (user_id,))
    row = await cursor.fetchone()
    if row:
        return row

    await db.execute(
        "INSERT INTO user_pvp (user_id) VALUES (?)",
        (user_id,),
    )
    await db.commit()

    cursor = await db.execute("SELECT * FROM user_pvp WHERE user_id = ?", (user_id,))
    return await cursor.fetchone()


async def get_or_create_crime(user_id: int) -> aiosqlite.Row:
    db = await get_db()
    cursor = await db.execute("SELECT * FROM user_crime WHERE user_id = ?", (user_id,))
    row = await cursor.fetchone()
    if row:
        return row

    await db.execute(
        "INSERT INTO user_crime (user_id) VALUES (?)",
        (user_id,),
    )
    await db.commit()

    cursor = await db.execute("SELECT * FROM user_crime WHERE user_id = ?", (user_id,))
    return await cursor.fetchone()


async def add_crime_actions(user_id: int, amount: int) -> None:
    if amount <= 0:
        return

    db = await get_db()
    await get_or_create_crime(user_id)
    await db.execute(
        "UPDATE user_crime SET crime_actions = crime_actions + ? WHERE user_id = ?",
        (amount, user_id),
    )
    await db.commit()


async def get_or_create_jobs(user_id: int) -> aiosqlite.Row:
    db = await get_db()
    cursor = await db.execute("SELECT * FROM user_jobs WHERE user_id = ?", (user_id,))
    row = await cursor.fetchone()
    if row:
        return row

    await db.execute(
        "INSERT INTO user_jobs (user_id) VALUES (?)",
        (user_id,),
    )
    await db.commit()

    cursor = await db.execute("SELECT * FROM user_jobs WHERE user_id = ?", (user_id,))
    return await cursor.fetchone()


async def create_market_listing(user_id: int, item_id: int, user_item_id: int, price: int) -> int:
    db = await get_db()
    now_ts = int(time.time())
    cursor = await db.execute(
        "INSERT INTO black_market_listings (seller_user_id, item_id, user_item_id, price, created_ts) VALUES (?, ?, ?, ?, ?)",
        (user_id, item_id, user_item_id, price, now_ts),
    )
    await db.commit()
    return cursor.lastrowid


async def get_market_listings(limit: int = 20, offset: int = 0) -> list[aiosqlite.Row]:
    db = await get_db()
    cursor = await db.execute(
        """
        SELECT bml.*, u.username, i.name, i.type, i.rarity, i.price as base_price
        FROM black_market_listings bml
        JOIN users u ON bml.seller_user_id = u.id
        JOIN items i ON bml.item_id = i.id
        WHERE bml.status = 'active'
        ORDER BY bml.created_ts DESC
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    )
    return await cursor.fetchall()


async def get_my_market_listings(user_id: int) -> list[aiosqlite.Row]:
    db = await get_db()
    cursor = await db.execute(
        """
        SELECT bml.*, i.name, i.type, i.rarity, i.price as base_price
        FROM black_market_listings bml
        JOIN items i ON bml.item_id = i.id
        WHERE bml.seller_user_id = ? AND bml.status = 'active'
        ORDER BY bml.created_ts DESC
        """,
        (user_id,),
    )
    return await cursor.fetchall()


async def cancel_market_listing(listing_id: int, seller_user_id: int) -> bool:
    db = await get_db()
    cursor = await db.execute(
        "SELECT * FROM black_market_listings WHERE id = ? AND seller_user_id = ? AND status = 'active'",
        (listing_id, seller_user_id),
    )
    listing = await cursor.fetchone()
    if not listing:
        return False

    await db.execute(
        "UPDATE black_market_listings SET status = 'cancelled' WHERE id = ?",
        (listing_id,),
    )
    await db.commit()
    return True


async def buy_market_listing(listing_id: int, buyer_user_id: int) -> bool:
    db = await get_db()
    await db.execute("BEGIN TRANSACTION")
    try:
        cursor = await db.execute(
            "SELECT * FROM black_market_listings WHERE id = ? AND status = 'active'",
            (listing_id,),
        )
        listing = await cursor.fetchone()
        if not listing:
            await db.rollback()
            return False

        if listing["seller_user_id"] == buyer_user_id:
            await db.rollback()
            return False

        cursor = await db.execute(
            "SELECT cash FROM characters WHERE user_id = ?",
            (buyer_user_id,),
        )
        buyer_char = await cursor.fetchone()
        if not buyer_char or buyer_char["cash"] < listing["price"]:
            await db.rollback()
            return False

        await db.execute(
            "UPDATE characters SET cash = cash - ? WHERE user_id = ?",
            (listing["price"], buyer_user_id),
        )
        await db.execute(
            "UPDATE characters SET cash = cash + ? WHERE user_id = ?",
            (listing["price"], listing["seller_user_id"]),
        )
        await db.execute(
            "UPDATE user_items SET user_id = ? WHERE id = ?",
            (buyer_user_id, listing["user_item_id"]),
        )
        await db.execute(
            "UPDATE black_market_listings SET status = 'sold' WHERE id = ?",
            (listing_id,),
        )
        await db.commit()
        return True
    except Exception:
        await db.rollback()
        raise
