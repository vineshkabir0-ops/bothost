"""
services/container_service.py
Business logic for container lifecycle.
Sits between handlers and docker_manager/repository.
"""
from __future__ import annotations

import asyncio
import datetime
from typing import Optional

from config import settings
from database import repository
from docker_manager import docker_manager
from utils.logging_setup import get_logger

log = get_logger(__name__)


class ContainerService:

    async def generate_container(self, user_id: int) -> dict:
        """
        Full /gen flow:
          1. Check total cap
          2. Check per-user cap
          3. Create Docker container
          4. Persist to DB
          5. Return connection info (with password — one-time)
        Raises RuntimeError with user-friendly message on failure.
        """
        # Global cap
        total = await repository.count_all_running_containers()
        if total >= settings.max_total_containers:
            raise RuntimeError("⚠️ System is at capacity. Try again later.")

        # Per-user cap
        user_count = await repository.count_running_containers(user_id)
        if user_count >= settings.max_containers_per_user:
            raise RuntimeError(
                f"⚠️ You already have {user_count} active container(s). "
                f"Delete one before creating another."
            )

        # Create Docker container
        result = await docker_manager.create_container(
            owner_id=user_id,
            expiry_hours=settings.container_expiry_hours,
        )

        # Persist (password NOT stored in DB)
        await repository.add_container(
            container_id=result["container_id"],
            container_name=result["container_name"],
            owner_id=user_id,
            ssh_user=result["ssh_user"],
            ssh_port=result["ssh_port"],
            expires_at=result["expires_at"],
        )

        await repository.add_log(
            action="container_created",
            user_id=user_id,
            detail=f"name={result['container_name']} port={result['ssh_port']}",
        )

        return result

    async def delete_container(self, user_id: int, container_name: str, is_admin: bool = False) -> str:
        """Delete a container. Admins can delete any; users only their own."""
        row = await repository.get_container_by_name(container_name)
        if not row:
            raise RuntimeError("Container not found.")

        if not is_admin and row["owner_id"] != user_id:
            raise RuntimeError("You don't own that container.")

        success = await docker_manager.destroy_container(container_name)
        if success:
            await repository.mark_container_expired(container_name)
            await repository.add_log(
                action="container_deleted",
                user_id=user_id,
                detail=f"name={container_name}",
            )
            return f"✅ Container `{container_name}` deleted."
        else:
            return f"⚠️ Container `{container_name}` may already be gone."

    async def cleanup_expired(self) -> int:
        """Find and destroy all expired containers. Called by scheduler."""
        expired = await repository.get_expired_containers()
        removed = 0
        for row in expired:
            name = row["container_name"]
            try:
                await docker_manager.destroy_container(name)
                await repository.mark_container_expired(name)
                removed += 1
                log.info("cleanup.expired", name=name, owner=row["owner_id"])
                await repository.add_log(
                    action="container_expired",
                    user_id=row["owner_id"],
                    detail=f"name={name}",
                )
            except Exception as exc:
                log.error("cleanup.error", name=name, error=str(exc))
        return removed

    async def startup_cleanup(self) -> int:
        """On bot startup, remove all Docker containers and mark DB rows expired."""
        removed_docker = await docker_manager.cleanup_all_bot_containers()
        # Mark all 'running' rows as expired in DB
        running = await repository.get_all_running_containers()
        for row in running:
            await repository.mark_container_expired(row["container_name"])
        log.info("startup_cleanup", docker=removed_docker, db=len(running))
        return removed_docker


container_service = ContainerService()
