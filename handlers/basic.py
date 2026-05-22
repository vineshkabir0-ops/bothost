"""
handlers/basic.py
/start and /help commands.
"""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from config import settings

router = Router()

_HELP_TEXT = """
<b>🖥️ VPS Access Manager Bot</b>

<b>User Commands:</b>
/start — Welcome message
/help — Show this help
/gen — Generate a temporary Docker sandbox
/mycontainers — List your active containers
/delete &lt;name&gt; — Delete a container

<b>Admin Commands:</b>
/admin — Admin panel
/stats — Bot statistics
/ban &lt;user_id&gt; [reason] — Ban a user
/unban &lt;user_id&gt; — Unban a user
/logs [user_id] — View recent logs

<b>How it works:</b>
• Each <code>/gen</code> creates an isolated Docker container
• You get SSH credentials valid for {expiry}h
• Container auto-deletes on expiry
• Max {max_per_user} containers per user

<b>⚠️ Security Notes:</b>
• No root/sudo access inside containers
• Containers are fully isolated
• All actions are logged
""".strip()


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    name = message.from_user.first_name if message.from_user else "there"
    await message.answer(
        f"👋 Hello, <b>{name}</b>!\n\n"
        "I create temporary isolated Docker sandbox environments "
        "accessible via SSH.\n\n"
        "Use /help for all commands.",
        parse_mode="HTML",
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    text = _HELP_TEXT.format(
        expiry=settings.container_expiry_hours,
        max_per_user=settings.max_containers_per_user,
    )
    await message.answer(text, parse_mode="HTML")
