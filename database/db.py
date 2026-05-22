"""
database/db.py
Async SQLite via aiosqlite.
Uses parameterised queries throughout — no string interpolation.
"""
from __future__ import annotations

import aiosqlite
from pathlib import Path
from utils.logging_setup import get_logger

log = get_logger(__name__)

_DB_PATH: Path | None = None
_conn: aiosqlite.Connection | None = None


async def init_db(db_path: Path) -> None:
    global _DB_PATH, _conn
    _DB_PATH = db_path
    _conn = await aiosqlite.connect(str(db_path))
    _conn.row_factory = aiosqlite.Row
    await _conn.execute("PRAGMA journal_mode=WAL")
    await _conn.execute("PRAGMA foreign_keys=ON")
    await _apply_schema(_conn)
    await _conn.commit()
    log.info("database.init", path=str(db_path))


async def get_db() -> aiosqlite.Connection:
    if _conn is None:
        raise RuntimeError("Database not initialised. Call init_db() first.")
    return _conn


async def close_db() -> None:
    global _conn
    if _conn:
        await _conn.close()
        _conn = None
        log.info("database.closed")


# ── Schema ────────────────────────────────────────────────────────────────────
_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id     INTEGER PRIMARY KEY,
    username    TEXT,
    first_name  TEXT,
    joined_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_seen   DATETIME DEFAULT CURRENT_TIMESTAMP,
    is_banned   INTEGER  DEFAULT 0,
    abuse_score INTEGER  DEFAULT 0
);

CREATE TABLE IF NOT EXISTS admins (
    user_id    INTEGER PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    granted_by INTEGER NOT NULL,
    granted_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS containers (
    id             INTEGER  PRIMARY KEY AUTOINCREMENT,
    container_id   TEXT     NOT NULL UNIQUE,   -- Docker container ID (short)
    container_name TEXT     NOT NULL UNIQUE,
    owner_id       INTEGER  NOT NULL REFERENCES users(user_id),
    ssh_user       TEXT     NOT NULL,
    ssh_port       INTEGER  NOT NULL,
    created_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
    expires_at     DATETIME NOT NULL,
    status         TEXT     DEFAULT 'running'  -- running | stopped | expired
);

CREATE TABLE IF NOT EXISTS logs (
    id         INTEGER  PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER,
    action     TEXT     NOT NULL,
    detail     TEXT,
    ip         TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS bans (
    user_id    INTEGER  PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    reason     TEXT,
    banned_by  INTEGER  NOT NULL,
    banned_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cooldowns (
    user_id      INTEGER NOT NULL,
    command      TEXT    NOT NULL,
    last_used    DATETIME DEFAULT CURRENT_TIMESTAMP,
    daily_count  INTEGER DEFAULT 0,
    daily_date   TEXT,                           -- ISO date YYYY-MM-DD
    PRIMARY KEY (user_id, command)
);

-- Indexes for common queries
CREATE INDEX IF NOT EXISTS idx_containers_owner  ON containers(owner_id);
CREATE INDEX IF NOT EXISTS idx_containers_status ON containers(status);
CREATE INDEX IF NOT EXISTS idx_logs_user         ON logs(user_id);
CREATE INDEX IF NOT EXISTS idx_logs_action       ON logs(action);
"""


async def _apply_schema(conn: aiosqlite.Connection) -> None:
    for statement in _SCHEMA.strip().split(";"):
        stmt = statement.strip()
        if stmt:
            await conn.execute(stmt)
