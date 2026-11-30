"""Lưu trữ SQLite: lịch sử giá vé, tin tức đã thấy, nhật ký thông báo."""
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "tracker.db"
_lock = threading.Lock()


def _conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def init():
    with _lock, _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS price_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                checked_at TEXT NOT NULL,
                origin TEXT NOT NULL,
                destination TEXT NOT NULL,
                flight_date TEXT NOT NULL,
                status TEXT NOT NULL,          -- ok | not_found | error
                price INTEGER,                 -- giá rẻ nhất (VND), NULL nếu không có
                airlines TEXT,
                stops INTEGER,
                depart_time TEXT,
                arrive_time TEXT,
                duration_min INTEGER,
                url TEXT,
                error TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_pc_route
                ON price_checks(origin, destination, flight_date, checked_at);

            -- giá rẻ nhất của TỪNG hãng (hoặc tổ hợp hãng khi nối chuyến) trong mỗi lượt kiểm tra
            CREATE TABLE IF NOT EXISTS price_offers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                check_id INTEGER NOT NULL,
                checked_at TEXT NOT NULL,
                origin TEXT NOT NULL,
                destination TEXT NOT NULL,
                flight_date TEXT NOT NULL,
                airline TEXT NOT NULL,
                price INTEGER NOT NULL,
                stops INTEGER,
                depart_time TEXT,
                arrive_time TEXT,
                duration_min INTEGER
            );
            CREATE INDEX IF NOT EXISTS idx_po_route
                ON price_offers(origin, destination, flight_date, airline);
            CREATE INDEX IF NOT EXISTS idx_po_check ON price_offers(check_id);

            CREATE TABLE IF NOT EXISTS news (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                link TEXT NOT NULL,
                source TEXT,
                published TEXT,
                first_seen TEXT NOT NULL,
                important INTEGER NOT NULL DEFAULT 0,
                notified INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                kind TEXT NOT NULL,            -- price_drop | on_sale | target | news | test
                message TEXT NOT NULL,
                sent INTEGER NOT NULL          -- 1 = đã gửi Telegram, 0 = chưa cấu hình/lỗi
            );

            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            """
        )


def now():
    return datetime.now().isoformat(timespec="seconds")


def execute(sql, params=()):
    with _lock, _conn() as c:
        cur = c.execute(sql, params)
        return cur.lastrowid


def query(sql, params=()):
    with _lock, _conn() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def get_meta(key, default=None):
    rows = query("SELECT value FROM meta WHERE key=?", (key,))
    return rows[0]["value"] if rows else default


def set_meta(key, value):
    execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )
