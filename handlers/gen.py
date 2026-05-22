"""
handlers/gen.py
/gen command — creates a temporary Docker sandbox.
"""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from config import settings
from database import repository
from filters import IsSubscribed
from services import container_service, cooldown_service
from utils.logging_setup import get_logger
from utils.validators import validate_safe_arg

log = get_logger(__name__)
router = Router()


@router.message(Command("gen"), IsSubscribed())
async def cmd_gen(message: Message) -> None:
    if not message.from_user:
        return
    user_id = message.from_user.id

    # ── 1. Cooldown check ─────────────────────────────────────────────────────
    allowed, reason = await cooldown_service.check_gen_cooldown(user_id)
    if not allowed:
        await message.answer(reason, parse_mode="Markdown")
        return

    # ── 2. Force-subscribe check already handled by IsSubscribed filter ───────

    # ── 3. Create container ───────────────────────────────────────────────────
    await message.answer("⚙️ Creating your sandbox environment… Please wait.")
    try:
        result = await container_service.generate_container(user_id)
    except RuntimeError as exc:
        await message.answer(str(exc))
        return
    except Exception as exc:
        log.error("gen.unexpected_error", user_id=user_id, error=str(exc))
        await message.answer("❌ An unexpected error occurred. Please try again later.")
        await repository.add_log(
            action="gen_error",
            user_id=user_id,
            detail=str(exc),
        )
        return

    # ── 4. Record cooldown ────────────────────────────────────────────────────
    await cooldown_service.record_gen_use(user_id)

    # ── 5. Send credentials via private message ───────────────────────────────
    # Credentials are sent ONCE and not stored. User must save them.
    expires_str = result["expires_at"].strftime("%Y-%m-%d %H:%M UTC")
    creds_text = (
        "✅ <b>Your Sandbox is Ready!</b>\n\n"
        "🔐 <b>SSH Connection Details</b>\n"
        f"<b>Host:</b> <code>YOUR_VPS_IP</code>\n"
        f"<b>Port:</b> <code>{result['ssh_port']}</code>\n"
        f"<b>Username:</b> <code>{result['ssh_user']}</code>\n"
        f"<b>Password:</b> <code>{result['ssh_password']}</code>\n\n"
        f"<b>Container:</b> <code>{result['container_name']}</code>\n"
        f"<b>Expires:</b> {expires_str}\n\n"
        "⚠️ <b>Save these credentials now — they won't be shown again!</b>\n"
        "🗑️ Use /delete to remove the container early.\n\n"
        "ℹ️ <i>No root/sudo access. Container is isolated.</i>"
    )

    # Always send credentials in private (DM)
    try:
        await message.bot.send_message(
            chat_id=user_id,
            text=creds_text,
            parse_mode="HTML",
        )
        if message.chat.id != user_id:
            await message.answer("✅ Credentials sent to your private messages!")
    except Exception:
        # If DM fails, send in current chat (ephemeral message)
        await message.answer(creds_text, parse_mode="HTML")

    log.info("gen.success", user_id=user_id, name=result["container_name"])
