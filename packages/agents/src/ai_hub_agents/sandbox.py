"""Coding sandbox — hardened Docker isolation when enabled."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SandboxPolicy:
    enabled: bool = False
    image: str = "python:3.12-slim"
    memory_mb: int = 512
    cpus: float = 1.0
    pids_limit: int = 128
    timeout_sec: int = 120
    network: str = "none"
    user: str = "65534:65534"  # nobody
    read_only_root: bool = True
    no_new_privileges: bool = True
    cap_drop_all: bool = True


def policy_from_env() -> SandboxPolicy:
    return SandboxPolicy(
        enabled=os.getenv("AIHUB_SANDBOX_ENABLED", "").strip() in {"1", "true", "yes"},
        image=os.getenv("AIHUB_SANDBOX_IMAGE", "python:3.12-slim"),
        memory_mb=int(os.getenv("AIHUB_SANDBOX_MEMORY_MB", "512")),
        cpus=float(os.getenv("AIHUB_SANDBOX_CPUS", "1")),
        pids_limit=int(os.getenv("AIHUB_SANDBOX_PIDS", "128")),
        timeout_sec=int(os.getenv("AIHUB_SANDBOX_TIMEOUT", "120")),
        network=os.getenv("AIHUB_SANDBOX_NETWORK", "none"),
    )


def run_in_sandbox(
    command: list[str],
    *,
    workdir: str | None = None,
    mount_worktree: str | None = None,
) -> dict:
    """Execute only when enabled; hardened defaults; never mounts host secrets."""
    pol = policy_from_env()
    if not pol.enabled:
        return {
            "ok": False,
            "status": "disabled",
            "error": "sandbox_disabled",
            "policy": pol.__dict__,
        }
    if not command or not isinstance(command, list) or not all(isinstance(x, str) for x in command):
        return {"ok": False, "error": "command_must_be_string_list"}
    try:
        import docker  # type: ignore
    except ImportError:
        return {"ok": False, "status": "unavailable", "error": "docker_sdk_not_installed"}

    volumes = {}
    if mount_worktree:
        host = Path(mount_worktree).resolve()
        # Refuse mounting sensitive host paths
        forbidden = {"/etc", "/root", "/home", "/var/run/docker.sock", "C:\\Windows"}
        if any(str(host).startswith(f) for f in forbidden):
            return {"ok": False, "error": "forbidden_mount"}
        volumes[str(host)] = {"bind": "/work", "mode": "rw"}

    client = docker.from_env()
    container = None
    try:
        host_config = client.api.create_host_config(
            mem_limit=f"{pol.memory_mb}m",
            nano_cpus=int(pol.cpus * 1e9),
            network_mode=pol.network,
            pids_limit=pol.pids_limit,
            binds={k: f"{v['bind']}:{v['mode']}" for k, v in volumes.items()} or None,
            cap_drop=["ALL"] if pol.cap_drop_all else None,
            security_opt=["no-new-privileges:true"] if pol.no_new_privileges else None,
            read_only=pol.read_only_root,
            privileged=False,
            tmpfs={"/tmp": "size=64m,mode=1777"},
        )
        container = client.api.create_container(
            pol.image,
            command=command,
            working_dir=workdir or "/work",
            user=pol.user,
            host_config=host_config,
            volumes=["/work"] if volumes else None,
        )
        client.api.start(container=container.get("Id"))
        result = client.api.wait(container=container.get("Id"), timeout=pol.timeout_sec)
        logs = client.api.logs(container=container.get("Id")).decode("utf-8", errors="replace")[-8000:]
        return {
            "ok": (result.get("StatusCode") if isinstance(result, dict) else result) == 0,
            "exit_code": result.get("StatusCode") if isinstance(result, dict) else result,
            "logs": logs,
            "hardened": True,
        }
    except Exception as exc:  # noqa: BLE001
        # Force kill on timeout / error
        try:
            if container and container.get("Id"):
                client.api.kill(container.get("Id"))
        except Exception:  # noqa: BLE001
            pass
        return {"ok": False, "error": str(exc), "hardened": True}
    finally:
        try:
            if container and container.get("Id"):
                client.api.remove_container(container.get("Id"), force=True)
        except Exception:  # noqa: BLE001
            pass
