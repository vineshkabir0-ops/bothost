"""
bot.py
Entry point for the Telegram VPS Manager Bot.

Boot sequence:
  1. Validate environment variables (pydantic)
  2. Setup logging
  3. Initialise database
  4. Run startup cleanup (remove orphaned containers)
  5. Register middlewares
  6. Register handlers
  7. Start background scheduler (expiry cleanup)
  8. Start polling
  9. Graceful shutdown on SIGINT/SIGTERM
"""
from __future__ import annotations

import asyncio
import signal
import sys
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from apscheduler.schedulers.asyncio import AsyncIOScheduler

# ── Config first — will raise on bad .env ─────────────────────────────────────
from config import settings

# ── Logging second (needs settings) ──────────────────────────────────────────
from utils.logging_setup import setup_logging, get_logger

setup_logging(
    log_level=settings.log_level,
    logs_dir=settings.logs_dir,
    max_bytes=settings.log_max_bytes,
    backup_count=settings.log_backup_count,
)
log = get_logger(__name__)

# ── Everything else ───────────────────────────────────────────────────────────
from database import init_db, close_db
from handlers import basic, gen, containers, admin
from middlewares import FloodProtectionMiddleware, AuthMiddleware
from services import container_service
from docker_manager import docker_manager


async def on_startup(bot: Bot) -> None:
    log.info("bot.startup")

    # Docker health check
    if not docker_manager.health_check():
        log.error("docker.not_available")
        sys.exit(1)
    log.info("docker.healthy")

    # DB
    await init_db(settings.db_path)

    # Remove orphaned containers from previous run
    removed = await container_service.startup_cleanup()
    log.info("startup_cleanup.done", removed=removed)

    # Notify owner
    try:
        await bot.send_message(
            settings.owner_id,
            "✅ <b>Bot started successfully.</b>\n"
            f"Docker: online | DB: ready | Cleaned up: {removed} containers",
            parse_mode="HTML",
        )
    except Exception:
        pass


async def on_shutdown(bot: Bot) -> None:
    log.info("bot.shutdown")
    await close_db()
    try:
        await bot.send_message(settings.owner_id, "🔴 Bot is shutting down.")
    except Exception:
        pass


async def cleanup_task() -> None:
    """Periodic task to destroy expired containers."""
    try:
        removed = await container_service.cleanup_expired()
        if removed:
            log.info("scheduler.cleanup", removed=removed)
    except Exception as exc:
        log.error("scheduler.cleanup_error", error=str(exc))


async def main() -> None:
    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()

    # ── Startup / shutdown hooks ──────────────────────────────────────────────
    dp.startup.register(lambda: on_startup(bot))
    dp.shutdown.register(lambda: on_shutdown(bot))

    # ── Middlewares (order matters: flood → auth) ─────────────────────────────
    dp.message.middleware(FloodProtectionMiddleware())
    dp.message.middleware(AuthMiddleware())

    # ── Routers ───────────────────────────────────────────────────────────────
    dp.include_router(basic.router)
    dp.include_router(gen.router)
    dp.include_router(containers.router)
    dp.include_router(admin.router)

    # ── Background scheduler ──────────────────────────────────────────────────
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(cleanup_task, "interval", minutes=5)
    scheduler.start()

    # ── Graceful shutdown on signal ───────────────────────────────────────────
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(
            sig,
            lambda: asyncio.create_task(dp.stop_polling()),
        )

    log.info("bot.polling_start")
    try:
        await dp.start_polling(bot, allowed_updates=["message"])
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        log.info("bot.exit")
