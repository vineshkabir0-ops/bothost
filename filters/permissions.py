"""
filters/permissions.py
Reusable Aiogram filters for role-based access control.
"""
from __future__ import annotations

from aiogram.filters import BaseFilter
from aiogram.types import Message

from config import settings
from database import repository
from utils.logging_setup import get_logger

log = get_logger(__name__)


class IsOwner(BaseFilter):
    """Passes only if the message sender is the bot owner."""

    async def __call__(self, message: Message) -> bool:
        if not message.from_user:
            return False
        result = message.from_user.id == settings.owner_id
        if not result:
            log.warning(
                "filter.owner_denied",
                user_id=message.from_user.id,
                command=message.text,
            )
        return result


class IsAdmin(BaseFilter):
    """Passes if sender is owner OR has admin role in DB."""

    async def __call__(self, message: Message) -> bool:
        if not message.from_user:
            return False
        uid = message.from_user.id
        if uid == settings.owner_id:
            return True
        return await repository.is_admin(uid)


class IsSubscribed(BaseFilter):
    """
    If FORCE_SUB_CHANNEL is configured, checks membership.
    Always passes if force_sub is disabled.
    """

    async def __call__(self, message: Message) -> bool:
        if not settings.force_sub_channel:
            return True
        if not message.from_user or not message.bot:
            return True
        try:
            member = await message.bot.get_chat_member(
                chat_id=settings.force_sub_channel,
                user_id=message.from_user.id,
            )
            return member.status not in ("left", "kicked", "banned")
        except Exception as exc:
            log.error("filter.subscribe_check_error", error=str(exc))
            return True  # Fail open if we can't check
