"""Sandbox adapter contracts — independent of McpManager."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol


@dataclass(frozen=True)
class SandboxLimits:
    """Hard caps applied by the production adapter (and supervisor where possible)."""

    cpu_cpus: float = 0.5
    memory_mb: int = 256
    pids: int = 64
    disk_mb: int = 128
    open_files: int = 64
    file_size_mb: int = 32
    wall_clock_seconds: float = 60.0
    stdout_bytes: int = 1_048_576  # 1 MiB
    stderr_bytes: int = 262_144  # 256 KiB
    tool_response_bytes: int = 1_048_576


DEFAULT_LIMITS = SandboxLimits()


@dataclass
class SandboxLaunchRequest:
    """Normalized request to launch an MCP STDIO server inside a sandbox."""

    command: str
    args: list[str]
    config: dict[str, Any]
    # Audit / tenancy (never secrets)
    hub_id: str | None = None
    tenant_id: str | None = None
    project_id: str | None = None
    actor_id: str | None = None
    tool: str | None = None
    trace_id: str | None = None
    server_id: str | None = None


@dataclass
class SandboxLaunchPlan:
    """Concrete argv/env for MCP SDK ``StdioServerParameters``.

    ``runtime`` is one of: ``docker``, ``trusted_local_dev``, ``fake``.
    Production path must never emit ``trusted_local_dev``.
    """

    command: str
    args: list[str]
    env: dict[str, str]
    runtime: str
    profile: str
    workspace_dir: Path | None = None
    image: str | None = None
    network_mode: str = "none"
    limits: SandboxLimits = field(default_factory=SandboxLimits)
    metadata: dict[str, Any] = field(default_factory=dict)
    # When True, caller must wipe workspace_dir after use
    owns_workspace: bool = False


class SandboxAdapter(Protocol):
    """Pluggable isolation runtime (container / microVM / OS sandbox / trusted local)."""

    name: str

    def prepare(self, request: SandboxLaunchRequest) -> SandboxLaunchPlan:
        """Build launch plan or raise ``McpRuntimeError`` (fail closed)."""

    def cleanup(self, plan: SandboxLaunchPlan) -> None:
        """Best-effort workspace / temp cleanup after session ends."""


def limits_from_config(config: dict[str, Any] | None) -> SandboxLimits:
    """Merge optional ``config.sandbox.limits`` over defaults."""
    base = DEFAULT_LIMITS
    raw = {}
    if isinstance(config, dict):
        sb = config.get("sandbox")
        if isinstance(sb, dict) and isinstance(sb.get("limits"), dict):
            raw = sb["limits"]
    return SandboxLimits(
        cpu_cpus=float(raw.get("cpu_cpus", base.cpu_cpus)),
        memory_mb=int(raw.get("memory_mb", base.memory_mb)),
        pids=int(raw.get("pids", base.pids)),
        disk_mb=int(raw.get("disk_mb", base.disk_mb)),
        open_files=int(raw.get("open_files", base.open_files)),
        file_size_mb=int(raw.get("file_size_mb", base.file_size_mb)),
        wall_clock_seconds=float(raw.get("wall_clock_seconds", base.wall_clock_seconds)),
        stdout_bytes=int(raw.get("stdout_bytes", base.stdout_bytes)),
        stderr_bytes=int(raw.get("stderr_bytes", base.stderr_bytes)),
        tool_response_bytes=int(raw.get("tool_response_bytes", base.tool_response_bytes)),
    )
