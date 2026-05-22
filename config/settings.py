"""
config/settings.py
Pydantic-based settings loader with full validation.
All values come from environment / .env — never hardcoded.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Telegram ──────────────────────────────────────────────
    bot_token: str = Field(..., min_length=40)
    owner_id: int = Field(...)

    # ── Force Subscribe ───────────────────────────────────────
    force_sub_channel: Optional[str] = Field(default=None)

    # ── Database ──────────────────────────────────────────────
    database_url: str = Field(default="sqlite+aiosqlite:///./data/bot.db")

    # ── Container ─────────────────────────────────────────────
    max_containers_per_user: int = Field(default=2, ge=1, le=10)
    max_total_containers: int = Field(default=50, ge=1, le=200)
    container_expiry_hours: int = Field(default=1, ge=1, le=24)
    container_cpu_limit: float = Field(default=0.5, ge=0.1, le=2.0)
    container_mem_limit: str = Field(default="256m")
    container_pids_limit: int = Field(default=50, ge=10, le=200)

    # ── Rate Limiting ─────────────────────────────────────────
    gen_cooldown_seconds: int = Field(default=300, ge=30)
    daily_gen_limit: int = Field(default=3, ge=1, le=20)
    flood_max_messages: int = Field(default=5, ge=1)
    flood_window_seconds: int = Field(default=10, ge=1)

    # ── Logging ───────────────────────────────────────────────
    log_level: str = Field(default="INFO")
    log_max_bytes: int = Field(default=10_485_760)
    log_backup_count: int = Field(default=5)

    # ── Security ──────────────────────────────────────────────
    credential_length: int = Field(default=20, ge=16, le=64)
    session_secret_key: str = Field(..., min_length=32)

    # ── Derived paths ─────────────────────────────────────────
    @property
    def data_dir(self) -> Path:
        p = BASE_DIR / "data"
        p.mkdir(exist_ok=True)
        return p

    @property
    def logs_dir(self) -> Path:
        p = BASE_DIR / "logs"
        p.mkdir(exist_ok=True)
        return p

    @property
    def db_path(self) -> Path:
        return self.data_dir / "bot.db"

    # ── Validators ────────────────────────────────────────────
    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        v = v.upper()
        if v not in valid:
            raise ValueError(f"log_level must be one of {valid}")
        return v

    @field_validator("container_mem_limit")
    @classmethod
    def validate_mem_limit(cls, v: str) -> str:
        import re
        if not re.fullmatch(r"\d+[kmgKMG]", v):
            raise ValueError("container_mem_limit must be like '256m', '1g', '512k'")
        return v.lower()

    @field_validator("bot_token")
    @classmethod
    def validate_token_format(cls, v: str) -> str:
        # Basic Telegram bot token format: digits:alphanumeric
        import re
        if not re.fullmatch(r"\d{8,12}:[A-Za-z0-9_-]{35,}", v):
            raise ValueError("BOT_TOKEN format looks invalid")
        return v

    @model_validator(mode="after")
    def warn_defaults(self) -> "Settings":
        if self.session_secret_key == "change_this_to_a_random_secret_key_at_least_32_chars":
            print(
                "[SECURITY WARNING] SESSION_SECRET_KEY is still the default value. "
                "Please change it in your .env file.",
                file=sys.stderr,
            )
        return self


# Singleton — import this everywhere
settings = Settings()  # type: ignore[call-arg]
