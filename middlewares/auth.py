"""
middlewares/auth.py
Runs on every incoming message:
  - Upserts the user record
  - Rejects banned users immediately
"""
from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject

from database import repository
from utils.logging_setup import get_logger

log = get_logger(__name__)


class AuthMiddleware(BaseMiddleware):

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        if not isinstance(event, Message):
            return await handler(event, data)

        user = event.from_user
        if not user:
            return await handler(event, data)

        # Upsert user
        await repository.upsert_user(
            user_id=user.id,
            username=user.username,
            first_name=user.first_name,
        )

        # Ban check
        if await repository.is_banned(user.id):
            await event.answer("🚫 You have been banned from using this bot.")
            log.warning("auth.banned_user_attempt", user_id=user.id)
            await repository.add_log(
                action="banned_access_attempt",
                user_id=user.id,
            )
            return  # Do not call handler

        # Inject helpers into handler data
        data["is_admin"] = await repository.is_admin(user.id)

        return await handler(event, data)
