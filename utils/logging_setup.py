"""
utils/logging_setup.py
Configures structlog with both console and rotating file output.
Passwords / tokens are scrubbed before any log line is emitted.
"""
from __future__ import annotations

import logging
import logging.handlers
import re
import sys
from pathlib import Path
from typing import Any, MutableMapping

import structlog


# ── Sensitive-data scrubber processor ────────────────────────────────────────
_REDACT_PATTERNS = [
    re.compile(r"(password[=: ]+)\S+", re.IGNORECASE),
    re.compile(r"(token[=: ]+)\S+", re.IGNORECASE),
    re.compile(r"(secret[=: ]+)\S+", re.IGNORECASE),
    re.compile(r"\d{8,12}:[A-Za-z0-9_-]{35,}"),  # Telegram bot token
]


def _scrub_secrets(
    logger: Any,
    method: str,
    event_dict: MutableMapping[str, Any],
) -> MutableMapping[str, Any]:
    """Remove sensitive values from log events."""
    msg = str(event_dict.get("event", ""))
    for pat in _REDACT_PATTERNS:
        msg = pat.sub(r"\1[REDACTED]" if pat.groups else "[REDACTED]", msg)
    event_dict["event"] = msg
    # Also scrub any extra kwarg values
    for key in list(event_dict.keys()):
        if key in ("password", "token", "secret", "credential"):
            event_dict[key] = "[REDACTED]"
    return event_dict


def setup_logging(log_level: str, logs_dir: Path, max_bytes: int, backup_count: int) -> None:
    """
    Call once at startup.
    Configures structlog + stdlib logging with:
      - Pretty console renderer (stdout)
      - JSON rotating file handler (logs/bot.log)
    """
    logs_dir.mkdir(parents=True, exist_ok=True)

    # --- stdlib root logger --------------------------------------------------
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Console handler (human-readable)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)

    # Rotating file handler (JSON, machine-readable)
    file_handler = logging.handlers.RotatingFileHandler(
        filename=logs_dir / "bot.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setLevel(log_level)

    # Security-events file handler
    security_handler = logging.handlers.RotatingFileHandler(
        filename=logs_dir / "security.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    security_handler.setLevel(logging.WARNING)

    for h in (console_handler, file_handler, security_handler):
        h.setFormatter(logging.Formatter("%(message)s"))
        root_logger.addHandler(h)

    # --- structlog -----------------------------------------------------------
    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        _scrub_secrets,
    ]

    structlog.configure(
        processors=shared_processors
        + [
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.dev.ConsoleRenderer(colors=True),
        ],
        foreign_pre_chain=shared_processors,
    )
    console_handler.setFormatter(formatter)

    json_formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(),
        ],
        foreign_pre_chain=shared_processors,
    )
    file_handler.setFormatter(json_formatter)
    security_handler.setFormatter(json_formatter)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
