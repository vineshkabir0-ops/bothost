"""
handlers/containers.py
/mycontainers and /delete commands.
"""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from database import repository
from filters import IsAdmin
from services import container_service
from utils.logging_setup import get_logger
from utils.validators import validate_container_name

log = get_logger(__name__)
router = Router()


@router.message(Command("mycontainers"))
async def cmd_mycontainers(message: Message) -> None:
    if not message.from_user:
        return
    user_id = message.from_user.id
    containers = await repository.get_containers_by_user(user_id)

    if not containers:
        await message.answer("📭 You have no active containers.")
        return

    lines = ["<b>🖥️ Your Active Containers</b>\n"]
    for c in containers:
        lines.append(
            f"• <code>{c['container_name']}</code>\n"
            f"  User: <code>{c['ssh_user']}</code> | Port: <code>{c['ssh_port']}</code>\n"
            f"  Expires: {c['expires_at']}\n"
        )
    lines.append("\nUse /delete &lt;name&gt; to remove one.")
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("delete"))
async def cmd_delete(message: Message, is_admin: bool = False) -> None:
    if not message.from_user:
        return
    user_id = message.from_user.id

    # Parse container name from command args
    parts = (message.text or "").strip().split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await message.answer(
            "❓ Usage: <code>/delete &lt;container_name&gt;</code>",
            parse_mode="HTML",
        )
        return

    raw_name = parts[1].strip()
    try:
        container_name = validate_container_name(raw_name)
    except ValueError:
        await message.answer("❌ Invalid container name.")
        await repository.add_log(
            action="delete_invalid_input",
            user_id=user_id,
            detail=f"raw={raw_name!r}",
        )
        return

    try:
        result_msg = await container_service.delete_container(
            user_id=user_id,
            container_name=container_name,
            is_admin=is_admin,
        )
        await message.answer(result_msg, parse_mode="Markdown")
    except RuntimeError as exc:
        await message.answer(str(exc))
    except Exception as exc:
        log.error("delete.unexpected_error", user_id=user_id, error=str(exc))
        await message.answer("❌ Failed to delete container. Please try again.")
