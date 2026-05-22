"""
utils/validators.py
Input validation helpers.
All user-supplied input must pass through these before use.
"""
from __future__ import annotations

import re
from typing import Optional


# ── Telegram IDs ─────────────────────────────────────────────────────────────
_TG_ID_RE = re.compile(r"^\d{5,15}$")


def validate_telegram_id(value: str | int) -> int:
    """Raise ValueError if not a plausible Telegram user/chat ID."""
    s = str(value).strip()
    if not _TG_ID_RE.match(s):
        raise ValueError(f"Invalid Telegram ID: {s!r}")
    return int(s)


# ── Container names ───────────────────────────────────────────────────────────
_CONTAINER_NAME_RE = re.compile(r"^tgvps_[0-9a-f]{12}$")


def validate_container_name(name: str) -> str:
    """Ensure container name matches our generated pattern."""
    name = name.strip()
    if not _CONTAINER_NAME_RE.match(name):
        raise ValueError(f"Invalid container name: {name!r}")
    return name


# ── Command arguments ─────────────────────────────────────────────────────────
_SAFE_ARG_RE = re.compile(r"^[a-zA-Z0-9_\-]{1,64}$")


def validate_safe_arg(arg: Optional[str]) -> Optional[str]:
    """Validate a generic alphanumeric argument."""
    if arg is None:
        return None
    arg = arg.strip()
    if not _SAFE_ARG_RE.match(arg):
        raise ValueError(f"Unsafe argument value: {arg!r}")
    return arg


# ── Numeric IDs from user text ────────────────────────────────────────────────
def parse_user_id_from_text(text: str) -> int:
    """
    Extract a user ID that a human typed, e.g. '/ban 123456789'.
    Raises ValueError on bad input.
    """
    parts = text.strip().split()
    if len(parts) < 2:
        raise ValueError("No user ID provided")
    return validate_telegram_id(parts[1])
