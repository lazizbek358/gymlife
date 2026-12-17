import os
from datetime import datetime, timezone

import aiosqlite

from config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id   INTEGER PRIMARY KEY,
    full_name TEXT,
    username  TEXT,
    joined_at TEXT
);
CREATE TABLE IF NOT EXISTS orders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pending',
    proof_file_id TEXT,
    proof_type    TEXT,
    amount        INTEGER NOT NULL,
    created_at    TEXT,
    decided_at    TEXT,
    decided_by    INTEGER,
    reject_reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id, status);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


async def init() -> None:
    folder = os.path.dirname(DB_PATH)
    if folder:
        os.makedirs(folder, exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()


async def add_user(user_id: int, full_name: str, username: str | None) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO users(user_id, full_name, username, joined_at) VALUES(?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET full_name=excluded.full_name, username=excluded.username",
            (user_id, full_name, username, now()),
        )
        await db.commit()


async def all_user_ids() -> list[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT user_id FROM users")
        return [r[0] for r in await cur.fetchall()]


async def create_order(user_id: int, file_id: str | None, proof_type: str, amount: int,
                       status: str = "pending", decided_by: int | None = None) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO orders(user_id, status, proof_file_id, proof_type, amount, created_at, decided_at, decided_by) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (user_id, status, file_id, proof_type, amount, now(),
             now() if status != "pending" else None, decided_by),
        )
        await db.commit()
        return cur.lastrowid


_ORDER_SELECT = (
    "SELECT o.*, u.full_name, u.username FROM orders o "
    "LEFT JOIN users u ON u.user_id = o.user_id "
)


async def get_order(order_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(_ORDER_SELECT + "WHERE o.id=?", (order_id,))
        return await cur.fetchone()


async def pending_orders(limit: int = 10):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            _ORDER_SELECT + "WHERE o.status='pending' ORDER BY o.id LIMIT ?", (limit,)
        )
        return await cur.fetchall()


async def has_status(user_id: int, status: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT 1 FROM orders WHERE user_id=? AND status=? LIMIT 1", (user_id, status)
        )
        return await cur.fetchone() is not None


async def set_status(order_id: int, status: str, admin_id: int, reason: str | None = None) -> bool:
    """Faqat 'pending' holatdagi buyurtmani o'zgartiradi. Ikki marta bosilsa False qaytaradi."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE orders SET status=?, decided_by=?, decided_at=?, reject_reason=? "
            "WHERE id=? AND status='pending'",
            (status, admin_id, now(), reason, order_id),
        )
        await db.commit()
        return cur.rowcount == 1


async def stats() -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        users = (await (await db.execute("SELECT COUNT(*) FROM users")).fetchone())[0]
        res = {"users": users}
        for st in ("pending", "approved", "rejected"):
            res[st] = (await (await db.execute(
                "SELECT COUNT(*) FROM orders WHERE status=?", (st,))).fetchone())[0]
        res["revenue"] = (await (await db.execute(
            "SELECT COALESCE(SUM(amount),0) FROM orders WHERE status='approved'")).fetchone())[0]
        return res


async def get_meta(key: str) -> str | None:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT value FROM meta WHERE key=?", (key,))
        row = await cur.fetchone()
        return row[0] if row else None


async def set_meta(key: str, value: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO meta(key, value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
        await db.commit()
