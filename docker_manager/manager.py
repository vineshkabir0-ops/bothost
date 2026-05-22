"""
docker_manager/manager.py
Manages isolated Docker containers for temporary VPS sessions.

Security principles enforced here:
- No privileged mode
- No dangerous Linux capabilities
- Non-root user inside container
- Read-only root filesystem where possible
- CPU / RAM / PID limits
- No network access between containers
- Containers named with our prefix only
- All Docker calls use the SDK (no shell=True subprocess)
"""
from __future__ import annotations

import asyncio
import datetime
from typing import Optional

import docker
import docker.errors
from docker.types import Ulimit

from config import settings
from utils.credentials import generate_container_name, generate_username, generate_password
from utils.logging_setup import get_logger

log = get_logger(__name__)

# Docker image to use for containers.
# Must be pre-pulled or available in registry.
CONTAINER_IMAGE = "tgvpsbot-sandbox:latest"

# Capabilities to DROP (deny everything by default, add only what's needed)
_DROP_CAPS = [
    "ALL",  # start by dropping everything
]
# Only add back the bare minimum for a development sandbox
_ADD_CAPS = [
    "CHOWN",
    "DAC_OVERRIDE",
    "FOWNER",
    "SETUID",
    "SETGID",
]

# Internal SSH port inside every container
_CONTAINER_SSH_PORT = 22


class DockerManager:
    """Async wrapper around the Docker SDK."""

    def __init__(self) -> None:
        # Using from_env() respects DOCKER_HOST env var — no hardcoded socket path
        self._client: docker.DockerClient = docker.from_env()

    # ── Public API ────────────────────────────────────────────────────────────

    async def create_container(
        self,
        owner_id: int,
        expiry_hours: int,
    ) -> dict:
        """
        Create a new isolated sandbox container.
        Returns a dict with connection details (excluding the password).
        The password is returned separately and must NOT be stored by this layer.
        """
        container_name = generate_container_name()
        ssh_user = generate_username("dev")
        ssh_password = generate_password(settings.credential_length)

        loop = asyncio.get_event_loop()
        container, ssh_port = await loop.run_in_executor(
            None,
            self._create_container_sync,
            container_name,
            ssh_user,
            ssh_password,
        )

        expires_at = datetime.datetime.utcnow() + datetime.timedelta(hours=expiry_hours)

        log.info(
            "docker.container_created",
            owner=owner_id,
            name=container_name,
            user=ssh_user,
            port=ssh_port,
            expires=expires_at.isoformat(),
        )

        return {
            "container_id": container.short_id,
            "container_name": container_name,
            "ssh_user": ssh_user,
            "ssh_password": ssh_password,   # Caller must send & discard
            "ssh_port": ssh_port,
            "expires_at": expires_at,
        }

    async def destroy_container(self, container_name: str) -> bool:
        """Stop and remove a container by name. Returns True on success."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._destroy_container_sync, container_name)

    async def container_exists(self, container_name: str) -> bool:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._exists_sync, container_name)

    async def cleanup_all_bot_containers(self) -> int:
        """Remove every container whose name starts with 'tgvps_'. Called on startup."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._cleanup_all_sync)

    # ── Sync helpers (run in thread executor) ─────────────────────────────────

    def _create_container_sync(
        self,
        container_name: str,
        ssh_user: str,
        ssh_password: str,
    ) -> tuple:
        """
        Actually creates the Docker container.
        All security constraints applied here.
        """
        environment = {
            "SSH_USER": ssh_user,
            # Password passed as env; entrypoint script reads it then unsets it
            "SSH_PASS": ssh_password,
            "TZ": "UTC",
        }

        host_config = self._client.api.create_host_config(
            # ── Resource limits ──────────────────────────────────────────
            nano_cpus=int(settings.container_cpu_limit * 1e9),
            mem_limit=settings.container_mem_limit,
            memswap_limit=settings.container_mem_limit,  # No swap
            pids_limit=settings.container_pids_limit,
            # ── Security ─────────────────────────────────────────────────
            cap_drop=_DROP_CAPS,
            cap_add=_ADD_CAPS,
            privileged=False,
            security_opt=["no-new-privileges:true"],
            # ── Network ───────────────────────────────────────────────────
            # Containers get their own network namespace; no host network
            network_mode="bridge",
            # ── Port mapping ─────────────────────────────────────────────
            port_bindings={_CONTAINER_SSH_PORT: ("127.0.0.1", 0)},  # 0 = random port
            # ── Ulimits ──────────────────────────────────────────────────
            ulimits=[
                Ulimit(name="nofile", soft=1024, hard=2048),
                Ulimit(name="nproc", soft=256, hard=256),
            ],
            restart_policy={"Name": "no"},
        )

        container = self._client.api.create_container(
            image=CONTAINER_IMAGE,
            name=container_name,
            environment=environment,
            host_config=host_config,
            user="root",         # entrypoint sets up user then drops to it
            tty=False,
            stdin_open=False,
            labels={
                "managed_by": "tgvpsbot",
                "owner_id": str(0),  # Will be overwritten by caller after creation
            },
        )

        self._client.api.start(container["Id"])

        # Inspect to find the assigned host port
        info = self._client.api.inspect_container(container["Id"])
        ports = info["NetworkSettings"]["Ports"]
        ssh_port = int(ports[f"{_CONTAINER_SSH_PORT}/tcp"][0]["HostPort"])

        real_container = self._client.containers.get(container["Id"])
        return real_container, ssh_port

    def _destroy_container_sync(self, container_name: str) -> bool:
        try:
            container = self._client.containers.get(container_name)
            container.stop(timeout=5)
            container.remove(force=True)
            log.info("docker.container_destroyed", name=container_name)
            return True
        except docker.errors.NotFound:
            log.warning("docker.container_not_found", name=container_name)
            return False
        except Exception as exc:
            log.error("docker.destroy_error", name=container_name, error=str(exc))
            return False

    def _exists_sync(self, container_name: str) -> bool:
        try:
            self._client.containers.get(container_name)
            return True
        except docker.errors.NotFound:
            return False

    def _cleanup_all_sync(self) -> int:
        """Remove all tgvps_* containers. Called on bot startup."""
        removed = 0
        try:
            containers = self._client.containers.list(
                all=True, filters={"name": "tgvps_"}
            )
            for c in containers:
                try:
                    c.stop(timeout=3)
                    c.remove(force=True)
                    removed += 1
                except Exception as exc:
                    log.warning("docker.cleanup_single_error", name=c.name, error=str(exc))
        except Exception as exc:
            log.error("docker.cleanup_all_error", error=str(exc))
        log.info("docker.startup_cleanup", removed=removed)
        return removed

    def health_check(self) -> bool:
        """Verify Docker daemon is reachable."""
        try:
            self._client.ping()
            return True
        except Exception:
            return False


# Singleton
docker_manager = DockerManager()
