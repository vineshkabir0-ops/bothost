"""
handlers/admin.py
Admin-only commands: /admin /stats /ban /unban /logs
All require IsAdmin or IsOwner filter.
"""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from config import settings
from database import repository
from docker_manager import docker_manager
from filters import IsAdmin, IsOwner
from utils.logging_setup import get_logger
from utils.validators import parse_user_id_from_text, validate_safe_arg

log = get_logger(__name__)
router = Router()


# ── /admin panel ──────────────────────────────────────────────────────────────
@router.message(Command("admin"), IsAdmin())
async def cmd_admin(message: Message) -> None:
    docker_ok = docker_manager.health_check()
    text = (
        "<b>⚙️ Admin Panel</b>\n\n"
        f"Docker: {'✅ Online' if docker_ok else '❌ Offline'}\n\n"
        "<b>Commands:</b>\n"
        "/stats — Bot statistics\n"
        "/ban &lt;uid&gt; [reason] — Ban user\n"
        "/unban &lt;uid&gt; — Unban user\n"
        "/logs [uid] — View logs\n"
        "/addadmin &lt;uid&gt; — Grant admin (owner only)\n"
        "/removeadmin &lt;uid&gt; — Revoke admin (owner only)\n"
        "/listadmins — List admins\n"
    )
    await message.answer(text, parse_mode="HTML")


# ── /stats ────────────────────────────────────────────────────────────────────
@router.message(Command("stats"), IsAdmin())
async def cmd_stats(message: Message) -> None:
    stats = await repository.get_stats()
    text = (
        "<b>📊 Bot Statistics</b>\n\n"
        f"👥 Total Users: <code>{stats['total_users']}</code>\n"
        f"🚫 Banned Users: <code>{stats['banned_users']}</code>\n"
        f"🖥️ Active Containers: <code>{stats['active_containers']}</code>\n"
        f"📦 Total Containers: <code>{stats['total_containers']}</code>\n"
        f"📋 Log Entries: <code>{stats['total_logs']}</code>\n"
        f"\n<i>Limits: {settings.max_containers_per_user}/user, "
        f"{settings.max_total_containers} total</i>"
    )
    await message.answer(text, parse_mode="HTML")


# ── /ban ──────────────────────────────────────────────────────────────────────
@router.message(Command("ban"), IsAdmin())
async def cmd_ban(message: Message) -> None:
    if not message.from_user:
        return
    try:
        target_id = parse_user_id_from_text(message.text or "")
    except ValueError as exc:
        await message.answer(f"❓ Usage: /ban &lt;user_id&gt; [reason]\n{exc}", parse_mode="HTML")
        return

    # Owner cannot be banned
    if target_id == settings.owner_id:
        await message.answer("❌ Cannot ban the owner.")
        return

    parts = (message.text or "").strip().split(maxsplit=2)
    reason = parts[2] if len(parts) > 2 else "No reason given"

    await repository.ban_user(
        user_id=target_id,
        reason=reason,
        banned_by=message.from_user.id,
    )
    await repository.add_log(
        action="user_banned",
        user_id=message.from_user.id,
        detail=f"target={target_id} reason={reason}",
    )
    log.warning("admin.ban", target=target_id, by=message.from_user.id, reason=reason)
    await message.answer(f"🚫 User <code>{target_id}</code> has been banned.", parse_mode="HTML")


# ── /unban ────────────────────────────────────────────────────────────────────
@router.message(Command("unban"), IsAdmin())
async def cmd_unban(message: Message) -> None:
    if not message.from_user:
        return
    try:
        target_id = parse_user_id_from_text(message.text or "")
    except ValueError as exc:
        await message.answer(f"❓ Usage: /unban &lt;user_id&gt;\n{exc}", parse_mode="HTML")
        return

    await repository.unban_user(target_id)
    await repository.add_log(
        action="user_unbanned",
        user_id=message.from_user.id,
        detail=f"target={target_id}",
    )
    await message.answer(f"✅ User <code>{target_id}</code> unbanned.", parse_mode="HTML")


# ── /logs ─────────────────────────────────────────────────────────────────────
@router.message(Command("logs"), IsAdmin())
async def cmd_logs(message: Message) -> None:
    parts = (message.text or "").strip().split(maxsplit=1)
    user_id_filter: int | None = None

    if len(parts) > 1:
        try:
            from utils.validators import validate_telegram_id
            user_id_filter = validate_telegram_id(parts[1])
        except ValueError:
            await message.answer("❌ Invalid user ID.")
            return

    if user_id_filter:
        rows = await repository.get_user_logs(user_id_filter, limit=20)
    else:
        rows = await repository.get_recent_logs(limit=20)

    if not rows:
        await message.answer("📭 No logs found.")
        return

    lines = [f"<b>📋 Recent Logs</b>\n"]
    for r in rows[:20]:
        lines.append(
            f"[{r['created_at']}] "
            f"uid={r['user_id']} "
            f"<b>{r['action']}</b>"
            + (f"\n  ↳ {r['detail']}" if r.get("detail") else "")
        )

    # Chunk to avoid message length limit
    text = "\n".join(lines)
    if len(text) > 4000:
        text = text[:4000] + "\n… (truncated)"
    await message.answer(text, parse_mode="HTML")


# ── /addadmin / /removeadmin / /listadmins (owner only) ───────────────────────
@router.message(Command("addadmin"), IsOwner())
async def cmd_addadmin(message: Message) -> None:
    if not message.from_user:
        return
    try:
        target_id = parse_user_id_from_text(message.text or "")
    except ValueError as exc:
        await message.answer(f"❓ Usage: /addadmin &lt;user_id&gt;\n{exc}", parse_mode="HTML")
        return

    await repository.add_admin(target_id, granted_by=message.from_user.id)
    await repository.add_log(
        action="admin_granted",
        user_id=message.from_user.id,
        detail=f"target={target_id}",
    )
    await message.answer(f"✅ User <code>{target_id}</code> is now an admin.", parse_mode="HTML")


@router.message(Command("removeadmin"), IsOwner())
async def cmd_removeadmin(message: Message) -> None:
    if not message.from_user:
        return
    try:
        target_id = parse_user_id_from_text(message.text or "")
    except ValueError as exc:
        await message.answer(f"❓ Usage: /removeadmin &lt;user_id&gt;\n{exc}", parse_mode="HTML")
        return

    await repository.remove_admin(target_id)
    await repository.add_log(
        action="admin_revoked",
        user_id=message.from_user.id,
        detail=f"target={target_id}",
    )
    await message.answer(f"✅ Admin access removed from <code>{target_id}</code>.", parse_mode="HTML")


@router.message(Command("listadmins"), IsAdmin())
async def cmd_listadmins(message: Message) -> None:
    admins = await repository.list_admins()
    if not admins:
        await message.answer("No admins configured (owner-only mode).")
        return
    lines = ["<b>👮 Admins</b>\n"]
    for a in admins:
        name = a.get("username") or a.get("first_name") or "Unknown"
        lines.append(f"• <code>{a['user_id']}</code> — {name} (granted by {a['granted_by']})")
    await message.answer("\n".join(lines), parse_mode="HTML")
