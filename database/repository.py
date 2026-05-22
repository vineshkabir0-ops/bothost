"""
database/repository.py
Data-access layer.
All queries are parameterised — no f-string SQL.
"""
from __future__ import annotations

import datetime
from typing import Any, Dict, List, Optional

from .db import get_db


# ── Users ─────────────────────────────────────────────────────────────────────
async def upsert_user(user_id: int, username: Optional[str], first_name: Optional[str]) -> None:
    db = await get_db()
    await db.execute(
        """
        INSERT INTO users (user_id, username, first_name, last_seen)
        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(user_id) DO UPDATE SET
            username   = excluded.username,
            first_name = excluded.first_name,
            last_seen  = CURRENT_TIMESTAMP
        """,
        (user_id, username, first_name),
    )
    await db.commit()


async def get_user(user_id: int) -> Optional[Dict[str, Any]]:
    db = await get_db()
    async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur:
        row = await cur.fetchone()
        return dict(row) if row else None


async def set_user_banned(user_id: int, banned: bool) -> None:
    db = await get_db()
    await db.execute("UPDATE users SET is_banned = ? WHERE user_id = ?", (int(banned), user_id))
    await db.commit()


async def increment_abuse_score(user_id: int, delta: int = 1) -> int:
    db = await get_db()
    await db.execute(
        "UPDATE users SET abuse_score = abuse_score + ? WHERE user_id = ?", (delta, user_id)
    )
    await db.commit()
    async with db.execute("SELECT abuse_score FROM users WHERE user_id = ?", (user_id,)) as cur:
        row = await cur.fetchone()
        return row["abuse_score"] if row else 0


async def get_all_users() -> List[Dict[str, Any]]:
    db = await get_db()
    async with db.execute("SELECT * FROM users ORDER BY joined_at DESC") as cur:
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


# ── Admins ────────────────────────────────────────────────────────────────────
async def add_admin(user_id: int, granted_by: int) -> None:
    db = await get_db()
    await db.execute(
        "INSERT OR REPLACE INTO admins (user_id, granted_by) VALUES (?, ?)",
        (user_id, granted_by),
    )
    await db.commit()


async def remove_admin(user_id: int) -> None:
    db = await get_db()
    await db.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
    await db.commit()


async def is_admin(user_id: int) -> bool:
    db = await get_db()
    async with db.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,)) as cur:
        return await cur.fetchone() is not None


async def list_admins() -> List[Dict[str, Any]]:
    db = await get_db()
    async with db.execute(
        "SELECT a.*, u.username, u.first_name FROM admins a "
        "JOIN users u ON u.user_id = a.user_id"
    ) as cur:
        return [dict(r) for r in await cur.fetchall()]


# ── Containers ────────────────────────────────────────────────────────────────
async def add_container(
    container_id: str,
    container_name: str,
    owner_id: int,
    ssh_user: str,
    ssh_port: int,
    expires_at: datetime.datetime,
) -> int:
    db = await get_db()
    cur = await db.execute(
        """
        INSERT INTO containers
            (container_id, container_name, owner_id, ssh_user, ssh_port, expires_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (container_id, container_name, owner_id, ssh_user, ssh_port, expires_at.isoformat()),
    )
    await db.commit()
    return cur.lastrowid  # type: ignore[return-value]


async def get_containers_by_user(user_id: int) -> List[Dict[str, Any]]:
    db = await get_db()
    async with db.execute(
        "SELECT * FROM containers WHERE owner_id = ? AND status = 'running' ORDER BY created_at DESC",
        (user_id,),
    ) as cur:
        return [dict(r) for r in await cur.fetchall()]


async def get_container_by_name(name: str) -> Optional[Dict[str, Any]]:
    db = await get_db()
    async with db.execute(
        "SELECT * FROM containers WHERE container_name = ?", (name,)
    ) as cur:
        row = await cur.fetchone()
        return dict(row) if row else None


async def mark_container_expired(container_name: str) -> None:
    db = await get_db()
    await db.execute(
        "UPDATE containers SET status = 'expired' WHERE container_name = ?", (container_name,)
    )
    await db.commit()


async def count_running_containers(user_id: int) -> int:
    db = await get_db()
    async with db.execute(
        "SELECT COUNT(*) AS cnt FROM containers WHERE owner_id = ? AND status = 'running'",
        (user_id,),
    ) as cur:
        row = await cur.fetchone()
        return row["cnt"]


async def count_all_running_containers() -> int:
    db = await get_db()
    async with db.execute(
        "SELECT COUNT(*) AS cnt FROM containers WHERE status = 'running'"
    ) as cur:
        row = await cur.fetchone()
        return row["cnt"]


async def get_expired_containers() -> List[Dict[str, Any]]:
    db = await get_db()
    async with db.execute(
        "SELECT * FROM containers WHERE status = 'running' AND expires_at <= CURRENT_TIMESTAMP"
    ) as cur:
        return [dict(r) for r in await cur.fetchall()]


async def get_all_running_containers() -> List[Dict[str, Any]]:
    db = await get_db()
    async with db.execute("SELECT * FROM containers WHERE status = 'running'") as cur:
        return [dict(r) for r in await cur.fetchall()]


# ── Logs ──────────────────────────────────────────────────────────────────────
async def add_log(
    action: str,
    user_id: Optional[int] = None,
    detail: Optional[str] = None,
    ip: Optional[str] = None,
) -> None:
    db = await get_db()
    await db.execute(
        "INSERT INTO logs (user_id, action, detail, ip) VALUES (?, ?, ?, ?)",
        (user_id, action, detail, ip),
    )
    await db.commit()


async def get_recent_logs(limit: int = 50) -> List[Dict[str, Any]]:
    db = await get_db()
    async with db.execute(
        "SELECT * FROM logs ORDER BY created_at DESC LIMIT ?", (limit,)
    ) as cur:
        return [dict(r) for r in await cur.fetchall()]


async def get_user_logs(user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
    db = await get_db()
    async with db.execute(
        "SELECT * FROM logs WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
        (user_id, limit),
    ) as cur:
        return [dict(r) for r in await cur.fetchall()]


# ── Bans ──────────────────────────────────────────────────────────────────────
async def ban_user(user_id: int, reason: Optional[str], banned_by: int) -> None:
    db = await get_db()
    await db.execute(
        "INSERT OR REPLACE INTO bans (user_id, reason, banned_by) VALUES (?, ?, ?)",
        (user_id, reason, banned_by),
    )
    await set_user_banned(user_id, True)


async def unban_user(user_id: int) -> None:
    db = await get_db()
    await db.execute("DELETE FROM bans WHERE user_id = ?", (user_id,))
    await set_user_banned(user_id, False)


async def is_banned(user_id: int) -> bool:
    db = await get_db()
    async with db.execute("SELECT 1 FROM bans WHERE user_id = ?", (user_id,)) as cur:
        return await cur.fetchone() is not None


async def list_bans() -> List[Dict[str, Any]]:
    db = await get_db()
    async with db.execute(
        "SELECT b.*, u.username FROM bans b LEFT JOIN users u ON u.user_id = b.user_id"
    ) as cur:
        return [dict(r) for r in await cur.fetchall()]


# ── Cooldowns ─────────────────────────────────────────────────────────────────
async def get_cooldown(user_id: int, command: str) -> Optional[Dict[str, Any]]:
    db = await get_db()
    async with db.execute(
        "SELECT * FROM cooldowns WHERE user_id = ? AND command = ?", (user_id, command)
    ) as cur:
        row = await cur.fetchone()
        return dict(row) if row else None


async def update_cooldown(user_id: int, command: str, today: str) -> None:
    """Upsert cooldown record; increment daily_count if same day, else reset."""
    db = await get_db()
    existing = await get_cooldown(user_id, command)
    if existing and existing["daily_date"] == today:
        await db.execute(
            """
            UPDATE cooldowns SET last_used = CURRENT_TIMESTAMP, daily_count = daily_count + 1
            WHERE user_id = ? AND command = ?
            """,
            (user_id, command),
        )
    else:
        await db.execute(
            """
            INSERT INTO cooldowns (user_id, command, last_used, daily_count, daily_date)
            VALUES (?, ?, CURRENT_TIMESTAMP, 1, ?)
            ON CONFLICT(user_id, command) DO UPDATE SET
                last_used   = CURRENT_TIMESTAMP,
                daily_count = 1,
                daily_date  = excluded.daily_date
            """,
            (user_id, command, today),
        )
    await db.commit()


# ── Stats ─────────────────────────────────────────────────────────────────────
async def get_stats() -> Dict[str, Any]:
    db = await get_db()
    async with db.execute("SELECT COUNT(*) AS cnt FROM users") as cur:
        total_users = (await cur.fetchone())["cnt"]
    async with db.execute("SELECT COUNT(*) AS cnt FROM users WHERE is_banned = 1") as cur:
        banned_users = (await cur.fetchone())["cnt"]
    async with db.execute("SELECT COUNT(*) AS cnt FROM containers WHERE status = 'running'") as cur:
        active_containers = (await cur.fetchone())["cnt"]
    async with db.execute("SELECT COUNT(*) AS cnt FROM containers") as cur:
        total_containers = (await cur.fetchone())["cnt"]
    async with db.execute("SELECT COUNT(*) AS cnt FROM logs") as cur:
        total_logs = (await cur.fetchone())["cnt"]
    return {
        "total_users": total_users,
        "banned_users": banned_users,
        "active_containers": active_containers,
        "total_containers": total_containers,
        "total_logs": total_logs,
    }
