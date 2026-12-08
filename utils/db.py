"""
Persistent storage for the bot, backed by SQLite (via aiosqlite).
One file, zero external services - good enough until you outgrow it,
at which point the same function signatures can move to Postgres.
"""

import aiosqlite
from datetime import datetime, timedelta, timezone

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER NOT NULL,
    guild_id INTEGER NOT NULL,
    balance INTEGER DEFAULT 100,
    bank INTEGER DEFAULT 0,
    xp INTEGER DEFAULT 0,
    level INTEGER DEFAULT 1,
    hunter_rank TEXT DEFAULT 'E',
    awakened INTEGER DEFAULT 0,
    stat_points INTEGER DEFAULT 0,
    strength INTEGER DEFAULT 10,
    agility INTEGER DEFAULT 10,
    last_daily TEXT,
    last_work TEXT,
    last_hunt TEXT,
    premium INTEGER DEFAULT 0,
    premium_until TEXT,
    last_message_at TEXT,
    bio TEXT,
    married_to INTEGER,
    reputation INTEGER DEFAULT 0,
    last_rep TEXT,
    rod_level INTEGER DEFAULT 1,
    pickaxe_level INTEGER DEFAULT 1,
    pvp_wins INTEGER DEFAULT 0,
    pvp_losses INTEGER DEFAULT 0,
    daily_streak INTEGER DEFAULT 0,
    streak_freeze INTEGER DEFAULT 0,
    PRIMARY KEY (user_id, guild_id)
);

CREATE TABLE IF NOT EXISTS warnings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    guild_id INTEGER NOT NULL,
    moderator_id INTEGER NOT NULL,
    reason TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS guild_config (
    guild_id INTEGER PRIMARY KEY,
    prefix TEXT,
    log_channel_id INTEGER,
    welcome_channel_id INTEGER,
    welcome_message TEXT,
    goodbye_channel_id INTEGER,
    goodbye_message TEXT,
    autorole_id INTEGER,
    xp_min INTEGER DEFAULT 5,
    xp_max INTEGER DEFAULT 15,
    starboard_channel_id INTEGER,
    starboard_threshold INTEGER DEFAULT 3,
    verification_enabled INTEGER DEFAULT 0,
    unverified_role_id INTEGER,
    verified_role_id INTEGER,
    raid_mode INTEGER DEFAULT 0,
    confess_channel_id INTEGER,
    antilink INTEGER DEFAULT 0,
    anticaps INTEGER DEFAULT 0,
    antiinvite INTEGER DEFAULT 0,
    antimention_limit INTEGER DEFAULT 0,
    ticket_category_id INTEGER,
    support_role_id INTEGER,
    suggestions_channel_id INTEGER
);

CREATE TABLE IF NOT EXISTS wallets (
    user_id INTEGER NOT NULL,
    coin TEXT NOT NULL,
    address TEXT NOT NULL,
    PRIMARY KEY (user_id, coin)
);

CREATE TABLE IF NOT EXISTS wallet_connections (
    user_id INTEGER NOT NULL,
    address TEXT COLLATE NOCASE NOT NULL,
    chain_id INTEGER NOT NULL CHECK (chain_id = 11155111),
    connected_at TEXT NOT NULL,
    last_synced_at TEXT,
    PRIMARY KEY (user_id, address)
);

CREATE TABLE IF NOT EXISTS wallet_sessions (
    user_id INTEGER PRIMARY KEY,
    challenge TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wallet_balance_cache (
    address TEXT COLLATE NOCASE NOT NULL,
    chain_id INTEGER NOT NULL CHECK (chain_id = 11155111),
    balance_wei TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (address, chain_id)
);

CREATE TABLE IF NOT EXISTS crypto_price_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('above', 'below')),
    target_usd REAL NOT NULL CHECK (target_usd > 0),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'triggered', 'unreachable', 'removed')),
    created_at TEXT NOT NULL,
    triggered_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_crypto_alerts_active
    ON crypto_price_alerts(status, symbol);

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    guild_id INTEGER,
    channel_id INTEGER,
    message TEXT NOT NULL,
    due_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'sent', 'failed'))
);
CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(status, due_at);

CREATE TABLE IF NOT EXISTS level_roles (
    guild_id INTEGER NOT NULL,
    level INTEGER NOT NULL,
    role_id INTEGER NOT NULL,
    PRIMARY KEY (guild_id, level)
);

CREATE TABLE IF NOT EXISTS giveaways (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    channel_id INTEGER NOT NULL,
    message_id INTEGER,
    prize TEXT,
    winner_count INTEGER DEFAULT 1,
    host_id INTEGER,
    end_time TEXT,
    ended INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS afk (
    user_id INTEGER NOT NULL,
    guild_id INTEGER NOT NULL,
    reason TEXT,
    since TEXT,
    PRIMARY KEY (user_id, guild_id)
);

CREATE TABLE IF NOT EXISTS tags (
    guild_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    content TEXT NOT NULL,
    created_by INTEGER,
    created_at TEXT,
    PRIMARY KEY (guild_id, name)
);

CREATE TABLE IF NOT EXISTS quotes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    added_by INTEGER,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS starboard_posts (
    original_message_id INTEGER PRIMARY KEY,
    starboard_message_id INTEGER,
    guild_id INTEGER NOT NULL,
    author_id INTEGER,
    star_count INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS confessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    author_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS invite_stats (
    guild_id INTEGER NOT NULL,
    inviter_id INTEGER NOT NULL,
    uses INTEGER DEFAULT 0,
    PRIMARY KEY (guild_id, inviter_id)
);

CREATE TABLE IF NOT EXISTS filtered_words (
    guild_id INTEGER NOT NULL,
    word TEXT NOT NULL,
    PRIMARY KEY (guild_id, word)
);

CREATE TABLE IF NOT EXISTS tickets (
    channel_id INTEGER PRIMARY KEY,
    guild_id INTEGER NOT NULL,
    opener_id INTEGER NOT NULL,
    status TEXT DEFAULT 'open',
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS suggestions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    author_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    status TEXT DEFAULT 'pending',
    message_id INTEGER,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS pets (
    user_id INTEGER NOT NULL,
    guild_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    species TEXT NOT NULL,
    hunger INTEGER DEFAULT 100,
    happiness INTEGER DEFAULT 100,
    level INTEGER DEFAULT 1,
    last_fed TEXT,
    last_played TEXT,
    created_at TEXT,
    PRIMARY KEY (user_id, guild_id)
);

CREATE TABLE IF NOT EXISTS fish_inventory (
    user_id INTEGER NOT NULL,
    guild_id INTEGER NOT NULL,
    fish_type TEXT NOT NULL,
    count INTEGER DEFAULT 0,
    PRIMARY KEY (user_id, guild_id, fish_type)
);

CREATE TABLE IF NOT EXISTS ore_inventory (
    user_id INTEGER NOT NULL,
    guild_id INTEGER NOT NULL,
    ore_type TEXT NOT NULL,
    count INTEGER DEFAULT 0,
    PRIMARY KEY (user_id, guild_id, ore_type)
);

CREATE TABLE IF NOT EXISTS items_inventory (
    user_id INTEGER NOT NULL,
    guild_id INTEGER NOT NULL,
    item_name TEXT NOT NULL,
    count INTEGER DEFAULT 0,
    PRIMARY KEY (user_id, guild_id, item_name)
);

CREATE TABLE IF NOT EXISTS embed_templates (
    guild_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    title TEXT,
    description TEXT,
    color TEXT,
    PRIMARY KEY (guild_id, name)
);

CREATE TABLE IF NOT EXISTS ore_inventory (
    user_id INTEGER NOT NULL,
    guild_id INTEGER NOT NULL,
    ore_type TEXT NOT NULL,
    count INTEGER DEFAULT 0,
    PRIMARY KEY (user_id, guild_id, ore_type)
);

CREATE TABLE IF NOT EXISTS items_inventory (
    user_id INTEGER NOT NULL,
    guild_id INTEGER NOT NULL,
    item_name TEXT NOT NULL,
    count INTEGER DEFAULT 0,
    PRIMARY KEY (user_id, guild_id, item_name)
);

CREATE TABLE IF NOT EXISTS embed_templates (
    guild_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    title TEXT,
    description TEXT,
    color TEXT,
    PRIMARY KEY (guild_id, name)
);

CREATE TABLE IF NOT EXISTS businesses (
    user_id INTEGER NOT NULL,
    guild_id INTEGER NOT NULL,
    business_type TEXT NOT NULL,
    level INTEGER DEFAULT 1,
    last_collected TEXT,
    created_at TEXT,
    PRIMARY KEY (user_id, guild_id)
);

CREATE TABLE IF NOT EXISTS clans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    owner_id INTEGER NOT NULL,
    wins INTEGER DEFAULT 0,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS clan_members (
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    clan_id INTEGER NOT NULL,
    PRIMARY KEY (guild_id, user_id)
);

CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    from_user INTEGER NOT NULL,
    to_user INTEGER NOT NULL,
    item_name TEXT NOT NULL,
    item_qty INTEGER NOT NULL,
    price_coins INTEGER NOT NULL,
    status TEXT DEFAULT 'pending',
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS blacklist (
    user_id INTEGER PRIMARY KEY,
    reason TEXT,
    added_at TEXT
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    guild_id INTEGER,
    coin TEXT NOT NULL,
    amount_usd REAL,
    deposit_address TEXT,
    tx_hash TEXT,
    status TEXT DEFAULT 'pending',
    created_at TEXT,
    confirmed_at TEXT
);
"""


async def init_db():
    import os
    os.makedirs(config.DATA_DIR, exist_ok=True)
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()


def _now():
    return datetime.now(timezone.utc).isoformat()


# ---------- users / economy / leveling ----------

async def get_user(user_id: int, guild_id: int) -> dict:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM users WHERE user_id = ? AND guild_id = ?", (user_id, guild_id)
        )
        row = await cur.fetchone()
        if row:
            return dict(row)
        await db.execute(
            "INSERT INTO users (user_id, guild_id) VALUES (?, ?)", (user_id, guild_id)
        )
        await db.commit()
        cur = await db.execute(
            "SELECT * FROM users WHERE user_id = ? AND guild_id = ?", (user_id, guild_id)
        )
        row = await cur.fetchone()
        return dict(row)


async def update_user(user_id: int, guild_id: int, **fields):
    if not fields:
        return
    await get_user(user_id, guild_id)  # ensure row exists
    cols = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [user_id, guild_id]
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            f"UPDATE users SET {cols} WHERE user_id = ? AND guild_id = ?", values
        )
        await db.commit()


async def add_balance(user_id: int, guild_id: int, amount: int):
    user = await get_user(user_id, guild_id)
    await update_user(user_id, guild_id, balance=user["balance"] + amount)
    return user["balance"] + amount


async def claim_daily_balance(user_id: int, guild_id: int, amount: int = 200) -> tuple[bool, int]:
    now = datetime.now(timezone.utc)
    async with aiosqlite.connect(config.DB_PATH) as connection:
        await connection.execute("BEGIN IMMEDIATE")
        await connection.execute(
            "INSERT OR IGNORE INTO users (user_id, guild_id) VALUES (?, ?)",
            (user_id, guild_id),
        )
        cur = await connection.execute(
            "SELECT last_daily FROM users WHERE user_id = ? AND guild_id = ?",
            (user_id, guild_id),
        )
        row = await cur.fetchone()
        if row[0]:
            next_claim = datetime.fromisoformat(row[0]) + timedelta(hours=24)
            remaining = int((next_claim - now).total_seconds())
            if remaining > 0:
                await connection.rollback()
                return False, remaining
        await connection.execute(
            "UPDATE users SET balance = balance + ?, last_daily = ? "
            "WHERE user_id = ? AND guild_id = ?",
            (amount, now.isoformat(), user_id, guild_id),
        )
        await connection.commit()
        return True, amount


async def claim_work_balance(
    user_id: int, guild_id: int, amount: int, cooldown_seconds: int = 3600
) -> tuple[bool, int]:
    now = datetime.now(timezone.utc)
    async with aiosqlite.connect(config.DB_PATH) as connection:
        await connection.execute("BEGIN IMMEDIATE")
        await connection.execute(
            "INSERT OR IGNORE INTO users (user_id, guild_id) VALUES (?, ?)",
            (user_id, guild_id),
        )
        cur = await connection.execute(
            "SELECT last_work FROM users WHERE user_id = ? AND guild_id = ?",
            (user_id, guild_id),
        )
        row = await cur.fetchone()
        if row[0]:
            next_claim = datetime.fromisoformat(row[0]) + timedelta(seconds=cooldown_seconds)
            remaining = int((next_claim - now).total_seconds())
            if remaining > 0:
                await connection.rollback()
                return False, remaining
        await connection.execute(
            "UPDATE users SET balance = balance + ?, last_work = ? "
            "WHERE user_id = ? AND guild_id = ?",
            (amount, now.isoformat(), user_id, guild_id),
        )
        await connection.commit()
        return True, amount


async def move_bank_balance(
    user_id: int, guild_id: int, amount: int, *, deposit: bool
) -> bool:
    if amount <= 0:
        return False
    async with aiosqlite.connect(config.DB_PATH) as connection:
        await connection.execute("BEGIN IMMEDIATE")
        await connection.execute(
            "INSERT OR IGNORE INTO users (user_id, guild_id) VALUES (?, ?)",
            (user_id, guild_id),
        )
        source, target = ("balance", "bank") if deposit else ("bank", "balance")
        cur = await connection.execute(
            f"UPDATE users SET {source} = {source} - ?, {target} = {target} + ? "
            f"WHERE user_id = ? AND guild_id = ? AND {source} >= ?",
            (amount, amount, user_id, guild_id, amount),
        )
        if cur.rowcount != 1:
            await connection.rollback()
            return False
        await connection.commit()
        return True


async def transfer_user_balance(
    sender_id: int, recipient_id: int, guild_id: int, amount: int
) -> bool:
    if amount <= 0 or sender_id == recipient_id:
        return False
    async with aiosqlite.connect(config.DB_PATH) as connection:
        await connection.execute("BEGIN IMMEDIATE")
        await connection.executemany(
            "INSERT OR IGNORE INTO users (user_id, guild_id) VALUES (?, ?)",
            [(sender_id, guild_id), (recipient_id, guild_id)],
        )
        cur = await connection.execute(
            "UPDATE users SET balance = balance - ? "
            "WHERE user_id = ? AND guild_id = ? AND balance >= ?",
            (amount, sender_id, guild_id, amount),
        )
        if cur.rowcount != 1:
            await connection.rollback()
            return False
        await connection.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ? AND guild_id = ?",
            (amount, recipient_id, guild_id),
        )
        await connection.commit()
        return True


async def add_xp(user_id: int, guild_id: int, amount: int):
    user = await get_user(user_id, guild_id)
    new_xp = user["xp"] + amount
    new_level = user["level"]
    leveled_up = False
    # simple curve: next level needs level*100 xp
    while new_xp >= new_level * 100:
        new_xp -= new_level * 100
        new_level += 1
        leveled_up = True
    await update_user(user_id, guild_id, xp=new_xp, level=new_level)
    return new_level, leveled_up


async def leaderboard(guild_id: int, by: str = "balance", limit: int = 10):
    assert by in ("balance", "xp", "level", "reputation", "daily_streak")
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            f"SELECT user_id, {by} FROM users WHERE guild_id = ? ORDER BY {by} DESC LIMIT ?",
            (guild_id, limit),
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


async def is_user_premium(user_id: int, guild_id: int) -> bool:
    user = await get_user(user_id, guild_id)
    if not user["premium"]:
        return False
    if user["premium_until"] is None:
        return True  # lifetime
    return datetime.fromisoformat(user["premium_until"]) > datetime.now(timezone.utc)


async def grant_premium(user_id: int, guild_id: int, until: str | None = None):
    await update_user(user_id, guild_id, premium=1, premium_until=until)


# ---------- warnings ----------

async def add_warning(user_id: int, guild_id: int, moderator_id: int, reason: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO warnings (user_id, guild_id, moderator_id, reason, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, guild_id, moderator_id, reason, _now()),
        )
        await db.commit()


async def get_warnings(user_id: int, guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM warnings WHERE user_id = ? AND guild_id = ? ORDER BY id",
            (user_id, guild_id),
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


async def clear_warnings(user_id: int, guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "DELETE FROM warnings WHERE user_id = ? AND guild_id = ?", (user_id, guild_id)
        )
        await db.commit()


# ---------- guild config ----------

async def get_guild_config(guild_id: int) -> dict:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM guild_config WHERE guild_id = ?", (guild_id,))
        row = await cur.fetchone()
        if row:
            return dict(row)
        await db.execute("INSERT INTO guild_config (guild_id) VALUES (?)", (guild_id,))
        await db.commit()
        cur = await db.execute("SELECT * FROM guild_config WHERE guild_id = ?", (guild_id,))
        row = await cur.fetchone()
        return dict(row)


async def set_guild_config(guild_id: int, **fields):
    if not fields:
        return
    await get_guild_config(guild_id)
    cols = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [guild_id]
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            f"UPDATE guild_config SET {cols} WHERE guild_id = ?", values
        )
        await db.commit()


# ---------- wallets ----------

async def link_wallet(user_id: int, coin: str, address: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO wallets (user_id, coin, address) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id, coin) DO UPDATE SET address = excluded.address",
            (user_id, coin, address),
        )
        await db.commit()


async def unlink_wallet(user_id: int, coin: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "DELETE FROM wallets WHERE user_id = ? AND coin = ?", (user_id, coin)
        )
        await db.commit()


async def get_wallets(user_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM wallets WHERE user_id = ?", (user_id,))
        rows = await cur.fetchall()
        return {r["coin"]: r["address"] for r in rows}


# ---------- externally connected EVM wallets ----------

async def create_wallet_session(user_id: int, challenge: str, expires_at: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "DELETE FROM wallet_sessions WHERE expires_at <= ?", (_now(),)
        )
        await db.execute(
            "INSERT INTO wallet_sessions (user_id, challenge, expires_at, created_at) "
            "VALUES (?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET "
            "challenge = excluded.challenge, expires_at = excluded.expires_at, created_at = excluded.created_at",
            (user_id, challenge, expires_at, _now()),
        )
        await db.commit()


async def get_wallet_session(user_id: int):
    now = _now()
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT challenge, expires_at FROM wallet_sessions "
            "WHERE user_id = ? AND expires_at > ?",
            (user_id, now),
        )
        row = await cur.fetchone()
        if not row:
            await db.execute(
                "DELETE FROM wallet_sessions WHERE user_id = ? AND expires_at <= ?",
                (user_id, now),
            )
            await db.commit()
        return dict(row) if row else None


async def complete_wallet_connection(user_id: int, address: str, chain_id: int, challenge: str) -> bool:
    now = _now()
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        cur = await db.execute(
            "DELETE FROM wallet_sessions WHERE user_id = ? AND challenge = ? AND expires_at > ?",
            (user_id, challenge, now),
        )
        if cur.rowcount != 1:
            await db.rollback()
            return False
        await db.execute(
            "INSERT INTO wallet_connections (user_id, address, chain_id, connected_at) "
            "VALUES (?, ?, ?, ?) ON CONFLICT(user_id, address) DO UPDATE SET "
            "chain_id = excluded.chain_id, connected_at = excluded.connected_at",
            (user_id, address, chain_id, now),
        )
        await db.commit()
        return True


async def get_wallet_connections(user_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM wallet_connections WHERE user_id = ? ORDER BY connected_at DESC",
            (user_id,),
        )
        return [dict(row) for row in await cur.fetchall()]


async def get_wallet_connection(user_id: int, address: str | None = None):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if address:
            cur = await db.execute(
                "SELECT * FROM wallet_connections WHERE user_id = ? AND address = ?",
                (user_id, address),
            )
        else:
            cur = await db.execute(
                "SELECT * FROM wallet_connections WHERE user_id = ? ORDER BY connected_at DESC LIMIT 1",
                (user_id,),
            )
        row = await cur.fetchone()
        return dict(row) if row else None


async def disconnect_wallet(user_id: int, address: str | None = None):
    async with aiosqlite.connect(config.DB_PATH) as db:
        if address:
            await db.execute(
                "DELETE FROM wallet_balance_cache WHERE address = ? "
                "AND address IN (SELECT address FROM wallet_connections WHERE user_id = ?)",
                (address, user_id),
            )
            await db.execute(
                "DELETE FROM wallet_connections WHERE user_id = ? AND address = ?",
                (user_id, address),
            )
        else:
            await db.execute(
                "DELETE FROM wallet_balance_cache WHERE address IN "
                "(SELECT address FROM wallet_connections WHERE user_id = ?)",
                (user_id,),
            )
            await db.execute("DELETE FROM wallet_connections WHERE user_id = ?", (user_id,))
        await db.commit()


async def get_cached_wallet_balance(address: str, chain_id: int, max_age_seconds: int = 20):
    cutoff = datetime.now(timezone.utc).timestamp() - max_age_seconds
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT balance_wei, updated_at FROM wallet_balance_cache "
            "WHERE address = ? AND chain_id = ?",
            (address, chain_id),
        )
        row = await cur.fetchone()
        if row and datetime.fromisoformat(row["updated_at"]).timestamp() >= cutoff:
            return dict(row)
        return None


async def cache_wallet_balance(address: str, chain_id: int, balance_wei: str):
    now = _now()
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO wallet_balance_cache (address, chain_id, balance_wei, updated_at) "
            "VALUES (?, ?, ?, ?) ON CONFLICT(address, chain_id) DO UPDATE SET "
            "balance_wei = excluded.balance_wei, updated_at = excluded.updated_at",
            (address, chain_id, balance_wei, now),
        )
        await db.execute(
            "UPDATE wallet_connections SET last_synced_at = ? "
            "WHERE address = ? AND chain_id = ?",
            (now, address, chain_id),
        )
        await db.commit()


async def create_crypto_price_alert(user_id: int, symbol: str, direction: str, target_usd: float) -> int:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO crypto_price_alerts "
            "(user_id, symbol, direction, target_usd, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, symbol.upper(), direction, target_usd, _now()),
        )
        await db.commit()
        return cur.lastrowid


async def get_crypto_price_alerts(user_id: int, active_only: bool = False):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        query = "SELECT * FROM crypto_price_alerts WHERE user_id = ?"
        args = [user_id]
        if active_only:
            query += " AND status = 'active'"
        query += " ORDER BY id DESC"
        cur = await db.execute(query, args)
        return [dict(row) for row in await cur.fetchall()]


async def get_active_crypto_price_alerts():
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM crypto_price_alerts WHERE status = 'active' ORDER BY id"
        )
        return [dict(row) for row in await cur.fetchall()]


async def remove_crypto_price_alert(user_id: int, alert_id: int) -> bool:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            "UPDATE crypto_price_alerts SET status = 'removed' "
            "WHERE user_id = ? AND id = ? AND status = 'active'",
            (user_id, alert_id),
        )
        await db.commit()
        return cur.rowcount == 1


async def mark_crypto_price_alert(alert_id: int, status: str):
    triggered_at = _now() if status == "triggered" else None
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "UPDATE crypto_price_alerts SET status = ?, triggered_at = ? WHERE id = ? AND status = 'active'",
            (status, triggered_at, alert_id),
        )
        await db.commit()


async def create_reminder(user_id: int, guild_id: int | None, channel_id: int | None,
                          message: str, due_at: str) -> int:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO reminders (user_id, guild_id, channel_id, message, due_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, guild_id, channel_id, message, due_at),
        )
        await db.commit()
        return cur.lastrowid


async def get_due_reminders():
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM reminders WHERE status = 'pending' AND due_at <= ? ORDER BY due_at",
            (_now(),),
        )
        return [dict(row) for row in await cur.fetchall()]


async def finish_reminder(reminder_id: int, sent: bool):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "UPDATE reminders SET status = ? WHERE id = ? AND status = 'pending'",
            ("sent" if sent else "failed", reminder_id),
        )
        await db.commit()


# ---------- blacklist ----------

async def add_blacklist(user_id: int, reason: str = "No reason given"):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO blacklist (user_id, reason, added_at) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET reason = excluded.reason",
            (user_id, reason, _now()),
        )
        await db.commit()


async def remove_blacklist(user_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("DELETE FROM blacklist WHERE user_id = ?", (user_id,))
        await db.commit()


async def is_blacklisted(user_id: int) -> bool:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute("SELECT 1 FROM blacklist WHERE user_id = ?", (user_id,))
        return await cur.fetchone() is not None


async def list_blacklist():
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM blacklist")
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


# ---------- payments ----------

async def create_payment(user_id: int, guild_id: int, coin: str, amount_usd: float, address: str) -> int:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO payments (user_id, guild_id, coin, amount_usd, deposit_address, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, 'pending', ?)",
            (user_id, guild_id, coin, amount_usd, address, _now()),
        )
        await db.commit()
        return cur.lastrowid


async def confirm_payment(payment_id: int, tx_hash: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "UPDATE payments SET status = 'confirmed', tx_hash = ?, confirmed_at = ? WHERE id = ?",
            (tx_hash, _now(), payment_id),
        )
        await db.commit()


async def get_pending_payments(user_id: int, coin: str | None = None):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if coin:
            cur = await db.execute(
                "SELECT * FROM payments WHERE user_id = ? AND coin = ? AND status = 'pending' "
                "ORDER BY id DESC",
                (user_id, coin),
            )
        else:
            cur = await db.execute(
                "SELECT * FROM payments WHERE user_id = ? AND status = 'pending' ORDER BY id DESC",
                (user_id,),
            )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


async def get_payment_history(user_id: int, limit: int = 10):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM payments WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


# ---------- level roles ----------

async def set_level_role(guild_id: int, level: int, role_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO level_roles (guild_id, level, role_id) VALUES (?, ?, ?) "
            "ON CONFLICT(guild_id, level) DO UPDATE SET role_id = excluded.role_id",
            (guild_id, level, role_id),
        )
        await db.commit()


async def remove_level_role(guild_id: int, level: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "DELETE FROM level_roles WHERE guild_id = ? AND level = ?", (guild_id, level)
        )
        await db.commit()


async def get_level_roles(guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM level_roles WHERE guild_id = ? ORDER BY level", (guild_id,)
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


async def get_level_role_for(guild_id: int, level: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM level_roles WHERE guild_id = ? AND level = ?", (guild_id, level)
        )
        row = await cur.fetchone()
        return dict(row) if row else None


# ---------- giveaways ----------

async def create_giveaway(guild_id: int, channel_id: int, prize: str, winner_count: int, host_id: int, end_time: str) -> int:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO giveaways (guild_id, channel_id, prize, winner_count, host_id, end_time, ended) "
            "VALUES (?, ?, ?, ?, ?, ?, 0)",
            (guild_id, channel_id, prize, winner_count, host_id, end_time),
        )
        await db.commit()
        return cur.lastrowid


async def set_giveaway_message(giveaway_id: int, message_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "UPDATE giveaways SET message_id = ? WHERE id = ?", (message_id, giveaway_id)
        )
        await db.commit()


async def end_giveaway(giveaway_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("UPDATE giveaways SET ended = 1 WHERE id = ?", (giveaway_id,))
        await db.commit()


async def get_giveaway(giveaway_id: int = None, message_id: int = None):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if message_id:
            cur = await db.execute("SELECT * FROM giveaways WHERE message_id = ?", (message_id,))
        else:
            cur = await db.execute("SELECT * FROM giveaways WHERE id = ?", (giveaway_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def get_due_giveaways():
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM giveaways WHERE ended = 0 AND end_time <= ? AND message_id IS NOT NULL",
            (_now(),),
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


async def get_active_giveaways(guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM giveaways WHERE guild_id = ? AND ended = 0 ORDER BY end_time", (guild_id,)
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


# ---------- afk / last seen ----------

async def set_afk(user_id: int, guild_id: int, reason: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO afk (user_id, guild_id, reason, since) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id, guild_id) DO UPDATE SET reason = excluded.reason, since = excluded.since",
            (user_id, guild_id, reason, _now()),
        )
        await db.commit()


async def clear_afk(user_id: int, guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("DELETE FROM afk WHERE user_id = ? AND guild_id = ?", (user_id, guild_id))
        await db.commit()


async def get_afk(user_id: int, guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM afk WHERE user_id = ? AND guild_id = ?", (user_id, guild_id)
        )
        row = await cur.fetchone()
        return dict(row) if row else None


async def touch_last_seen(user_id: int, guild_id: int):
    await get_user(user_id, guild_id)
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "UPDATE users SET last_message_at = ? WHERE user_id = ? AND guild_id = ?",
            (_now(), user_id, guild_id),
        )
        await db.commit()


# ---------- tags ----------

async def create_tag(guild_id: int, name: str, content: str, created_by: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO tags (guild_id, name, content, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
            (guild_id, name.lower(), content, created_by, _now()),
        )
        await db.commit()


async def edit_tag(guild_id: int, name: str, content: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "UPDATE tags SET content = ? WHERE guild_id = ? AND name = ?",
            (content, guild_id, name.lower()),
        )
        await db.commit()


async def delete_tag(guild_id: int, name: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "DELETE FROM tags WHERE guild_id = ? AND name = ?", (guild_id, name.lower())
        )
        await db.commit()


async def get_tag(guild_id: int, name: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM tags WHERE guild_id = ? AND name = ?", (guild_id, name.lower())
        )
        row = await cur.fetchone()
        return dict(row) if row else None


async def list_tags(guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT name FROM tags WHERE guild_id = ? ORDER BY name", (guild_id,))
        rows = await cur.fetchall()
        return [r["name"] for r in rows]


# ---------- quotes ----------

async def add_quote(guild_id: int, content: str, added_by: int) -> int:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO quotes (guild_id, content, added_by, created_at) VALUES (?, ?, ?, ?)",
            (guild_id, content, added_by, _now()),
        )
        await db.commit()
        return cur.lastrowid


async def delete_quote(guild_id: int, quote_id: int) -> bool:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            "DELETE FROM quotes WHERE guild_id = ? AND id = ?", (guild_id, quote_id)
        )
        await db.commit()
        return cur.rowcount > 0


async def get_quote(guild_id: int, quote_id: int = None):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if quote_id is not None:
            cur = await db.execute(
                "SELECT * FROM quotes WHERE guild_id = ? AND id = ?", (guild_id, quote_id)
            )
        else:
            cur = await db.execute(
                "SELECT * FROM quotes WHERE guild_id = ? ORDER BY RANDOM() LIMIT 1", (guild_id,)
            )
        row = await cur.fetchone()
        return dict(row) if row else None


async def count_quotes(guild_id: int) -> int:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute("SELECT COUNT(*) FROM quotes WHERE guild_id = ?", (guild_id,))
        row = await cur.fetchone()
        return row[0] if row else 0


# ---------- starboard ----------

async def get_starboard_post(original_message_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM starboard_posts WHERE original_message_id = ?", (original_message_id,)
        )
        row = await cur.fetchone()
        return dict(row) if row else None


async def upsert_starboard_post(original_message_id: int, guild_id: int, author_id: int, star_count: int, starboard_message_id: int | None = None):
    async with aiosqlite.connect(config.DB_PATH) as db:
        existing = await get_starboard_post(original_message_id)
        if existing:
            if starboard_message_id is None:
                starboard_message_id = existing["starboard_message_id"]
            await db.execute(
                "UPDATE starboard_posts SET star_count = ?, starboard_message_id = ? WHERE original_message_id = ?",
                (star_count, starboard_message_id, original_message_id),
            )
        else:
            await db.execute(
                "INSERT INTO starboard_posts (original_message_id, starboard_message_id, guild_id, author_id, star_count) "
                "VALUES (?, ?, ?, ?, ?)",
                (original_message_id, starboard_message_id, guild_id, author_id, star_count),
            )
        await db.commit()


async def delete_starboard_post(original_message_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("DELETE FROM starboard_posts WHERE original_message_id = ?", (original_message_id,))
        await db.commit()


async def top_starred_authors(guild_id: int, limit: int = 10):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT author_id, SUM(star_count) as total_stars FROM starboard_posts "
            "WHERE guild_id = ? GROUP BY author_id ORDER BY total_stars DESC LIMIT ?",
            (guild_id, limit),
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


# ---------- confessions ----------

async def add_confession(guild_id: int, author_id: int, content: str) -> int:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO confessions (guild_id, author_id, content, created_at) VALUES (?, ?, ?, ?)",
            (guild_id, author_id, content, _now()),
        )
        await db.commit()
        return cur.lastrowid


async def get_confession(guild_id: int, confession_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM confessions WHERE guild_id = ? AND id = ?", (guild_id, confession_id)
        )
        row = await cur.fetchone()
        return dict(row) if row else None


async def count_confessions(guild_id: int) -> int:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute("SELECT COUNT(*) FROM confessions WHERE guild_id = ?", (guild_id,))
        row = await cur.fetchone()
        return row[0] if row else 0


# ---------- invite tracking ----------

async def credit_invite(guild_id: int, inviter_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO invite_stats (guild_id, inviter_id, uses) VALUES (?, ?, 1) "
            "ON CONFLICT(guild_id, inviter_id) DO UPDATE SET uses = uses + 1",
            (guild_id, inviter_id),
        )
        await db.commit()


async def get_invite_count(guild_id: int, inviter_id: int) -> int:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            "SELECT uses FROM invite_stats WHERE guild_id = ? AND inviter_id = ?", (guild_id, inviter_id)
        )
        row = await cur.fetchone()
        return row[0] if row else 0


async def invite_leaderboard(guild_id: int, limit: int = 10):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT inviter_id, uses FROM invite_stats WHERE guild_id = ? ORDER BY uses DESC LIMIT ?",
            (guild_id, limit),
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


# ---------- word filter ----------

async def add_filtered_word(guild_id: int, word: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO filtered_words (guild_id, word) VALUES (?, ?)",
            (guild_id, word.lower()),
        )
        await db.commit()


async def remove_filtered_word(guild_id: int, word: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "DELETE FROM filtered_words WHERE guild_id = ? AND word = ?", (guild_id, word.lower())
        )
        await db.commit()


async def get_filtered_words(guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute("SELECT word FROM filtered_words WHERE guild_id = ?", (guild_id,))
        rows = await cur.fetchall()
        return [r[0] for r in rows]


# ---------- tickets ----------

async def create_ticket(channel_id: int, guild_id: int, opener_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO tickets (channel_id, guild_id, opener_id, status, created_at) VALUES (?, ?, ?, 'open', ?)",
            (channel_id, guild_id, opener_id, _now()),
        )
        await db.commit()


async def get_ticket(channel_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM tickets WHERE channel_id = ?", (channel_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def close_ticket(channel_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("UPDATE tickets SET status = 'closed' WHERE channel_id = ?", (channel_id,))
        await db.commit()


# ---------- suggestions ----------

async def add_suggestion(guild_id: int, author_id: int, content: str) -> int:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO suggestions (guild_id, author_id, content, status, created_at) VALUES (?, ?, ?, 'pending', ?)",
            (guild_id, author_id, content, _now()),
        )
        await db.commit()
        return cur.lastrowid


async def set_suggestion_message(suggestion_id: int, message_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "UPDATE suggestions SET message_id = ? WHERE id = ?", (message_id, suggestion_id)
        )
        await db.commit()


async def set_suggestion_status(suggestion_id: int, status: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("UPDATE suggestions SET status = ? WHERE id = ?", (status, suggestion_id))
        await db.commit()


async def get_suggestion(suggestion_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM suggestions WHERE id = ?", (suggestion_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def list_pending_suggestions(guild_id: int, limit: int = 10):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM suggestions WHERE guild_id = ? AND status = 'pending' ORDER BY id DESC LIMIT ?",
            (guild_id, limit),
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


# ---------- social: bio, marriage, reputation ----------

async def set_bio(user_id: int, guild_id: int, bio: str):
    await update_user(user_id, guild_id, bio=bio)


async def set_marriage(user_id: int, guild_id: int, partner_id: int | None):
    await update_user(user_id, guild_id, married_to=partner_id)


async def touch_rep_cooldown(user_id: int, guild_id: int):
    await update_user(user_id, guild_id, last_rep=_now())


async def add_reputation(user_id: int, guild_id: int, amount: int = 1):
    user = await get_user(user_id, guild_id)
    await update_user(user_id, guild_id, reputation=user["reputation"] + amount)


# ---------- pets ----------

async def create_pet(user_id: int, guild_id: int, name: str, species: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO pets (user_id, guild_id, name, species, hunger, happiness, level, last_fed, last_played, created_at) "
            "VALUES (?, ?, ?, ?, 100, 100, 1, ?, ?, ?)",
            (user_id, guild_id, name, species, _now(), _now(), _now()),
        )
        await db.commit()


async def get_pet(user_id: int, guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM pets WHERE user_id = ? AND guild_id = ?", (user_id, guild_id))
        row = await cur.fetchone()
        return dict(row) if row else None


async def update_pet(user_id: int, guild_id: int, **fields):
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [user_id, guild_id]
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(f"UPDATE pets SET {cols} WHERE user_id = ? AND guild_id = ?", values)
        await db.commit()


async def release_pet(user_id: int, guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("DELETE FROM pets WHERE user_id = ? AND guild_id = ?", (user_id, guild_id))
        await db.commit()


# ---------- fishing ----------

async def add_fish(user_id: int, guild_id: int, fish_type: str, amount: int = 1):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO fish_inventory (user_id, guild_id, fish_type, count) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id, guild_id, fish_type) DO UPDATE SET count = count + excluded.count",
            (user_id, guild_id, fish_type, amount),
        )
        await db.commit()


async def get_fish_inventory(user_id: int, guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT fish_type, count FROM fish_inventory WHERE user_id = ? AND guild_id = ? AND count > 0",
            (user_id, guild_id),
        )
        rows = await cur.fetchall()
        return {r["fish_type"]: r["count"] for r in rows}


async def clear_fish(user_id: int, guild_id: int, fish_type: str = None):
    async with aiosqlite.connect(config.DB_PATH) as db:
        if fish_type:
            await db.execute(
                "UPDATE fish_inventory SET count = 0 WHERE user_id = ? AND guild_id = ? AND fish_type = ?",
                (user_id, guild_id, fish_type),
            )
        else:
            await db.execute(
                "UPDATE fish_inventory SET count = 0 WHERE user_id = ? AND guild_id = ?", (user_id, guild_id)
            )
        await db.commit()


# ---------- mining (ore) ----------

async def add_ore(user_id: int, guild_id: int, ore_type: str, amount: int = 1):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO ore_inventory (user_id, guild_id, ore_type, count) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id, guild_id, ore_type) DO UPDATE SET count = count + excluded.count",
            (user_id, guild_id, ore_type, amount),
        )
        await db.commit()


async def get_ore_inventory(user_id: int, guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT ore_type, count FROM ore_inventory WHERE user_id = ? AND guild_id = ? AND count > 0",
            (user_id, guild_id),
        )
        rows = await cur.fetchall()
        return {r["ore_type"]: r["count"] for r in rows}


async def spend_ore(user_id: int, guild_id: int, ore_type: str, amount: int) -> bool:
    inv = await get_ore_inventory(user_id, guild_id)
    if inv.get(ore_type, 0) < amount:
        return False
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "UPDATE ore_inventory SET count = count - ? WHERE user_id = ? AND guild_id = ? AND ore_type = ?",
            (amount, user_id, guild_id, ore_type),
        )
        await db.commit()
    return True


async def clear_ore(user_id: int, guild_id: int, ore_type: str = None):
    async with aiosqlite.connect(config.DB_PATH) as db:
        if ore_type:
            await db.execute(
                "UPDATE ore_inventory SET count = 0 WHERE user_id = ? AND guild_id = ? AND ore_type = ?",
                (user_id, guild_id, ore_type),
            )
        else:
            await db.execute(
                "UPDATE ore_inventory SET count = 0 WHERE user_id = ? AND guild_id = ?", (user_id, guild_id)
            )
        await db.commit()


# ---------- crafted items ----------

async def add_item(user_id: int, guild_id: int, item_name: str, amount: int = 1):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO items_inventory (user_id, guild_id, item_name, count) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id, guild_id, item_name) DO UPDATE SET count = count + excluded.count",
            (user_id, guild_id, item_name, amount),
        )
        await db.commit()


async def remove_item(user_id: int, guild_id: int, item_name: str, amount: int = 1) -> bool:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT count FROM items_inventory WHERE user_id = ? AND guild_id = ? AND item_name = ?",
            (user_id, guild_id, item_name),
        )
        row = await cur.fetchone()
        if not row or row["count"] < amount:
            return False
        await db.execute(
            "UPDATE items_inventory SET count = count - ? WHERE user_id = ? AND guild_id = ? AND item_name = ?",
            (amount, user_id, guild_id, item_name),
        )
        await db.commit()
        return True


async def get_items_inventory(user_id: int, guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT item_name, count FROM items_inventory WHERE user_id = ? AND guild_id = ? AND count > 0",
            (user_id, guild_id),
        )
        rows = await cur.fetchall()
        return {r["item_name"]: r["count"] for r in rows}


# ---------- embed templates ----------

async def save_embed_template(guild_id: int, name: str, title: str, description: str, color: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO embed_templates (guild_id, name, title, description, color) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(guild_id, name) DO UPDATE SET title=excluded.title, description=excluded.description, color=excluded.color",
            (guild_id, name.lower(), title, description, color),
        )
        await db.commit()


async def get_embed_template(guild_id: int, name: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM embed_templates WHERE guild_id = ? AND name = ?", (guild_id, name.lower())
        )
        row = await cur.fetchone()
        return dict(row) if row else None


async def list_embed_templates(guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute("SELECT name FROM embed_templates WHERE guild_id = ? ORDER BY name", (guild_id,))
        rows = await cur.fetchall()
        return [r[0] for r in rows]


# ---------- business ----------

async def create_business(user_id: int, guild_id: int, business_type: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO businesses (user_id, guild_id, business_type, level, last_collected, created_at) "
            "VALUES (?, ?, ?, 1, ?, ?)",
            (user_id, guild_id, business_type, _now(), _now()),
        )
        await db.commit()


async def get_business(user_id: int, guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM businesses WHERE user_id = ? AND guild_id = ?", (user_id, guild_id))
        row = await cur.fetchone()
        return dict(row) if row else None


async def update_business(user_id: int, guild_id: int, **fields):
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [user_id, guild_id]
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(f"UPDATE businesses SET {cols} WHERE user_id = ? AND guild_id = ?", values)
        await db.commit()


async def delete_business(user_id: int, guild_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("DELETE FROM businesses WHERE user_id = ? AND guild_id = ?", (user_id, guild_id))
        await db.commit()


# ---------- clans ----------

async def create_clan(guild_id: int, name: str, owner_id: int) -> int:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO clans (guild_id, name, owner_id, wins, created_at) VALUES (?, ?, ?, 0, ?)",
            (guild_id, name, owner_id, _now()),
        )
        clan_id = cur.lastrowid
        await db.execute(
            "INSERT INTO clan_members (guild_id, user_id, clan_id) VALUES (?, ?, ?)",
            (guild_id, owner_id, clan_id),
        )
        await db.commit()
        return clan_id


async def get_clan_by_name(guild_id: int, name: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM clans WHERE guild_id = ? AND LOWER(name) = LOWER(?)", (guild_id, name)
        )
        row = await cur.fetchone()
        return dict(row) if row else None


async def get_user_clan(guild_id: int, user_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT clans.* FROM clans JOIN clan_members ON clans.id = clan_members.clan_id "
            "WHERE clan_members.guild_id = ? AND clan_members.user_id = ?",
            (guild_id, user_id),
        )
        row = await cur.fetchone()
        return dict(row) if row else None


async def join_clan(guild_id: int, user_id: int, clan_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "INSERT INTO clan_members (guild_id, user_id, clan_id) VALUES (?, ?, ?)",
            (guild_id, user_id, clan_id),
        )
        await db.commit()


async def leave_clan(guild_id: int, user_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("DELETE FROM clan_members WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
        await db.commit()


async def get_clan_members(guild_id: int, clan_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            "SELECT user_id FROM clan_members WHERE guild_id = ? AND clan_id = ?", (guild_id, clan_id)
        )
        rows = await cur.fetchall()
        return [r[0] for r in rows]


async def disband_clan(guild_id: int, clan_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("DELETE FROM clan_members WHERE guild_id = ? AND clan_id = ?", (guild_id, clan_id))
        await db.execute("DELETE FROM clans WHERE guild_id = ? AND id = ?", (guild_id, clan_id))
        await db.commit()


async def add_clan_win(clan_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("UPDATE clans SET wins = wins + 1 WHERE id = ?", (clan_id,))
        await db.commit()


async def clan_leaderboard(guild_id: int, limit: int = 10):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM clans WHERE guild_id = ? ORDER BY wins DESC LIMIT ?", (guild_id, limit)
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


# ---------- trades ----------

async def create_trade(guild_id: int, from_user: int, to_user: int, item_name: str, item_qty: int, price_coins: int) -> int:
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO trades (guild_id, from_user, to_user, item_name, item_qty, price_coins, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)",
            (guild_id, from_user, to_user, item_name, item_qty, price_coins, _now()),
        )
        await db.commit()
        return cur.lastrowid


async def get_trade(trade_id: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM trades WHERE id = ?", (trade_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def set_trade_status(trade_id: int, status: str):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute("UPDATE trades SET status = ? WHERE id = ?", (status, trade_id))
        await db.commit()


async def get_trade_history(user_id: int, limit: int = 10):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM trades WHERE from_user = ? OR to_user = ? ORDER BY id DESC LIMIT ?",
            (user_id, user_id, limit),
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


# ---------- pvp stats ----------

async def record_pvp_result(winner_id: int, loser_id: int, guild_id: int):
    winner = await get_user(winner_id, guild_id)
    loser = await get_user(loser_id, guild_id)
    await update_user(winner_id, guild_id, pvp_wins=winner["pvp_wins"] + 1)
    await update_user(loser_id, guild_id, pvp_losses=loser["pvp_losses"] + 1)


async def pvp_leaderboard(guild_id: int, limit: int = 10):
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT user_id, pvp_wins, pvp_losses FROM users WHERE guild_id = ? ORDER BY pvp_wins DESC LIMIT ?",
            (guild_id, limit),
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


# ---------- streaks ----------

async def set_streak(user_id: int, guild_id: int, streak: int):
    await update_user(user_id, guild_id, daily_streak=streak)


async def add_streak_freeze(user_id: int, guild_id: int, amount: int = 1):
    user = await get_user(user_id, guild_id)
    await update_user(user_id, guild_id, streak_freeze=user["streak_freeze"] + amount)


async def use_streak_freeze(user_id: int, guild_id: int) -> bool:
    user = await get_user(user_id, guild_id)
    if user["streak_freeze"] <= 0:
        return False
    await update_user(user_id, guild_id, streak_freeze=user["streak_freeze"] - 1)
    return True
