"""
لایه‌ی دیتابیس (SQLite) — نگهداری نگاشت «آیدی عددی مشتری در تلگرام» به «سرور(های) او».

هر سرور با یک شناسه‌ی یکتا مشخص می‌شه: ترجیحاً service_id در WHMCS (که تغییر نمی‌کنه)
و در کنارش IP و یک برچسب دلخواه هم ذخیره می‌شه تا نمایش برای ادمین راحت‌تر باشه.
"""
import sqlite3
from contextlib import contextmanager
from typing import Optional

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS customer_servers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL,
    service_id TEXT NOT NULL,      -- شناسه‌ی سرویس در WHMCS (یا هر شناسه‌ی یکتای دیگه)
    ip_address TEXT,
    label TEXT,                    -- برچسب دلخواه، مثلا "سرور اصلی"
    added_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(telegram_id, service_id)
);

CREATE TABLE IF NOT EXISTS pending_admin_actions (
    telegram_id INTEGER PRIMARY KEY,
    action TEXT NOT NULL,          -- مثلا "awaiting_customer_id" یا "awaiting_service_id"
    data TEXT
);
"""


@contextmanager
def get_conn():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def is_admin(telegram_id: int) -> bool:
    return telegram_id in config.ADMIN_IDS


def add_customer_server(telegram_id: int, service_id: str, ip_address: str = "", label: str = "") -> None:
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO customer_servers (telegram_id, service_id, ip_address, label)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(telegram_id, service_id) DO UPDATE SET
                 ip_address=excluded.ip_address, label=excluded.label""",
            (telegram_id, service_id, ip_address, label),
        )


def remove_customer_server(telegram_id: int, service_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM customer_servers WHERE telegram_id=? AND service_id=?",
            (telegram_id, service_id),
        )
        return cur.rowcount > 0


def get_customer_servers(telegram_id: int) -> list[sqlite3.Row]:
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM customer_servers WHERE telegram_id=? ORDER BY added_at",
            (telegram_id,),
        ).fetchall()


def get_owner_of_service(service_id: str) -> Optional[int]:
    """پیدا کردن این‌که یک سرویس مشخص متعلق به کدوم آیدی تلگرامه (برای جلوگیری از دسترسی غیرمجاز)."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT telegram_id FROM customer_servers WHERE service_id=? LIMIT 1",
            (service_id,),
        ).fetchone()
        return row["telegram_id"] if row else None


def list_all_mappings() -> list[sqlite3.Row]:
    with get_conn() as conn:
        return conn.execute("SELECT * FROM customer_servers ORDER BY telegram_id").fetchall()


# --- مدیریت وضعیت گفتگوی مرحله‌ای ادمین (برای افزودن مشتری با چند پیام) ---

def set_pending_action(telegram_id: int, action: str, data: str = "") -> None:
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO pending_admin_actions (telegram_id, action, data)
               VALUES (?, ?, ?)
               ON CONFLICT(telegram_id) DO UPDATE SET action=excluded.action, data=excluded.data""",
            (telegram_id, action, data),
        )


def get_pending_action(telegram_id: int) -> Optional[sqlite3.Row]:
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM pending_admin_actions WHERE telegram_id=?", (telegram_id,)
        ).fetchone()


def clear_pending_action(telegram_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM pending_admin_actions WHERE telegram_id=?", (telegram_id,))
