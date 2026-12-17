"""Coding sandbox policy — Docker isolation contract (execution gated)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class SandboxPolicy:
    enabled: bool = False
    image: str = "python:3.12-slim"
    memory_mb: int = 512
    cpus: float = 1.0
    timeout_sec: int = 120
    network: str = "none"
    user: str = "65534:65534"  # nobody


def policy_from_env() -> SandboxPolicy:
    return SandboxPolicy(
        enabled=os.getenv("AIHUB_SANDBOX_ENABLED", "").strip() in {"1", "true", "yes"},
        image=os.getenv("AIHUB_SANDBOX_IMAGE", "python:3.12-slim"),
        memory_mb=int(os.getenv("AIHUB_SANDBOX_MEMORY_MB", "512")),
        cpus=float(os.getenv("AIHUB_SANDBOX_CPUS", "1")),
        timeout_sec=int(os.getenv("AIHUB_SANDBOX_TIMEOUT", "120")),
        network=os.getenv("AIHUB_SANDBOX_NETWORK", "none"),
    )


def run_in_sandbox(command: list[str], *, workdir: str | None = None) -> dict:
    """Execute only when explicitly enabled; never run untrusted code on host."""
    pol = policy_from_env()
    if not pol.enabled:
        return {
            "ok": False,
            "status": "disabled",
            "error": "sandbox_disabled",
            "policy": pol.__dict__,
        }
    try:
        import docker  # type: ignore
    except ImportError:
        return {"ok": False, "status": "unavailable", "error": "docker_sdk_not_installed"}

    client = docker.from_env()
    try:
        container = client.containers.run(
            pol.image,
            command=command,
            working_dir=workdir or "/work",
            mem_limit=f"{pol.memory_mb}m",
            nano_cpus=int(pol.cpus * 1e9),
            network_mode=pol.network,
            user=pol.user,
            detach=True,
            remove=True,
        )
        result = container.wait(timeout=pol.timeout_sec)
        logs = container.logs().decode("utf-8", errors="replace")[-8000:]
        return {"ok": result.get("StatusCode", 1) == 0, "exit_code": result.get("StatusCode"), "logs": logs}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}
