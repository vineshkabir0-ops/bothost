"""
middlewares/flood_protection.py
Aiogram middleware that rejects requests from users who send too many
messages in a short time window.
Tracks counts in memory — fast and no DB overhead.
"""
from __future__ import annotations

import time
from collections import defaultdict
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject

from config import settings
from utils.logging_setup import get_logger

log = get_logger(__name__)

# {user_id: [timestamp1, timestamp2, ...]}
_flood_tracker: Dict[int, list] = defaultdict(list)


class FloodProtectionMiddleware(BaseMiddleware):
    """
    Allow at most `max_messages` messages per `window_seconds`.
    Silently drops excess messages (no error sent to user, to avoid spamming).
    """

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

        user_id = user.id
        now = time.monotonic()
        window = settings.flood_window_seconds
        max_msg = settings.flood_max_messages

        # Clean up old timestamps
        _flood_tracker[user_id] = [
            ts for ts in _flood_tracker[user_id] if now - ts < window
        ]

        if len(_flood_tracker[user_id]) >= max_msg:
            log.warning(
                "flood.blocked",
                user_id=user_id,
                count=len(_flood_tracker[user_id]),
            )
            return  # Drop silently

        _flood_tracker[user_id].append(now)
        return await handler(event, data)
