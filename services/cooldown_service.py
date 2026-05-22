"""
services/cooldown_service.py
Manages per-user command cooldowns and daily generation limits.
"""
from __future__ import annotations

import datetime

from config import settings
from database import repository
from utils.logging_setup import get_logger

log = get_logger(__name__)


class CooldownService:

    async def check_gen_cooldown(self, user_id: int) -> tuple[bool, str]:
        """
        Returns (allowed: bool, reason: str).
        Checks both per-command cooldown and daily limit.
        """
        today = datetime.date.today().isoformat()
        record = await repository.get_cooldown(user_id, "gen")

        if record:
            # --- Daily limit ---
            if record["daily_date"] == today and record["daily_count"] >= settings.daily_gen_limit:
                return False, (
                    f"⏳ Daily limit reached ({settings.daily_gen_limit}/day). "
                    f"Come back tomorrow!"
                )

            # --- Per-command cooldown ---
            if record["last_used"]:
                last = datetime.datetime.fromisoformat(record["last_used"])
                elapsed = (datetime.datetime.utcnow() - last).total_seconds()
                remaining = settings.gen_cooldown_seconds - elapsed
                if remaining > 0:
                    mins, secs = divmod(int(remaining), 60)
                    if mins:
                        time_str = f"{mins}m {secs}s"
                    else:
                        time_str = f"{secs}s"
                    return False, f"⏳ Cooldown active. Try again in **{time_str}**."

        return True, ""

    async def record_gen_use(self, user_id: int) -> None:
        today = datetime.date.today().isoformat()
        await repository.update_cooldown(user_id, "gen", today)


cooldown_service = CooldownService()
