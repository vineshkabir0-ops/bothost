"""
utils/credentials.py
Cryptographically secure credential generation.
Uses the secrets module — never random or uuid.
"""
from __future__ import annotations

import secrets
import string


_SAFE_CHARS = string.ascii_letters + string.digits
_SSH_USER_CHARS = string.ascii_lowercase + string.digits


def generate_password(length: int = 20) -> str:
    """
    Generate a URL-safe random password of `length` characters.
    Guarantees at least one upper, one lower, one digit.
    """
    if length < 8:
        raise ValueError("Password length must be >= 8")
    while True:
        pwd = "".join(secrets.choice(_SAFE_CHARS) for _ in range(length))
        if (
            any(c.isupper() for c in pwd)
            and any(c.islower() for c in pwd)
            and any(c.isdigit() for c in pwd)
        ):
            return pwd


def generate_username(prefix: str = "user") -> str:
    """Generate a random non-root container username."""
    suffix = "".join(secrets.choice(_SSH_USER_CHARS) for _ in range(8))
    name = f"{prefix}_{suffix}"
    # Extra guard: never allow root/sudo variants
    forbidden = {"root", "sudo", "admin", "wheel", "operator"}
    if name.lower() in forbidden:  # pragma: no cover
        return generate_username(prefix)
    return name


def generate_container_name() -> str:
    """Generate a unique Docker container name."""
    token = secrets.token_hex(6)
    return f"tgvps_{token}"


def generate_session_token() -> str:
    """Generate a 32-byte URL-safe token for session identification."""
    return secrets.token_urlsafe(32)
