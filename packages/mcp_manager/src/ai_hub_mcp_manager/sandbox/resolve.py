"""Select sandbox adapter and prepare STDIO launch — fail closed in production."""

from __future__ import annotations

import logging
import os
import shutil
from typing import Any

from ai_hub_mcp_manager.errors import McpRuntimeError
from ai_hub_mcp_manager.sandbox.contracts import SandboxLaunchPlan, SandboxLaunchRequest
from ai_hub_mcp_manager.sandbox.docker_adapter import DockerSandboxAdapter
from ai_hub_mcp_manager.sandbox.fake_adapter import FakeSandboxAdapter
from ai_hub_mcp_manager.sandbox.local_trusted import TrustedLocalAdapter
from ai_hub_mcp_manager.sandbox.profiles import (
    ExecutionProfile,
    resolve_execution_profile,
    trusted_local_allowed,
)
from ai_hub_mcp_manager.stdio_policy import resolve_command

log = logging.getLogger(__name__)

# Tests only
_ADAPTER_OVERRIDE: Any = None


def set_sandbox_adapter_override(adapter: Any | None) -> None:
    """Tests only — inject a fake adapter."""
    global _ADAPTER_OVERRIDE
    _ADAPTER_OVERRIDE = adapter


def sandbox_audit_metadata(plan: SandboxLaunchPlan) -> dict[str, Any]:
    """Fields safe to attach to audit / invoke results."""
    return {
        "sandbox_runtime": plan.runtime,
        "sandbox_profile": plan.profile,
        "sandbox_network": plan.network_mode,
        "sandbox_image": plan.image,
        "sandbox_limits": {
            "cpu_cpus": plan.limits.cpu_cpus,
            "memory_mb": plan.limits.memory_mb,
            "pids": plan.limits.pids,
            "wall_clock_seconds": plan.limits.wall_clock_seconds,
            "stdout_bytes": plan.limits.stdout_bytes,
            "tool_response_bytes": plan.limits.tool_response_bytes,
        },
        **{
            k: v
            for k, v in (plan.metadata or {}).items()
            if k not in {"package_pins"} and not str(k).lower().endswith(("token", "secret", "password"))
        },
        "package_pins": (plan.metadata or {}).get("package_pins") or {},
    }


def _prefer_trusted_local(config: dict[str, Any], profile: ExecutionProfile) -> bool:
    sb = config.get("sandbox") if isinstance(config.get("sandbox"), dict) else {}
    forced = str(sb.get("runtime") or config.get("sandbox_runtime") or "").strip().lower()
    if forced in {"trusted_local", "trusted_local_dev", "host"}:
        return True
    if forced in {"docker", "podman", "container"}:
        return False
    return trusted_local_allowed(profile) and not sb.get("image") and not config.get("image")


def prepare_stdio_launch(
    config: dict[str, Any],
    *,
    hub_id: str | None = None,
    tenant_id: str | None = None,
    project_id: str | None = None,
    actor_id: str | None = None,
    tool: str | None = None,
    trace_id: str | None = None,
    server_id: str | None = None,
) -> SandboxLaunchPlan:
    """Resolve command allowlist + sandbox adapter. Never falls back to bare host in production."""
    profile = resolve_execution_profile(config=config)
    command = resolve_command(str(config.get("command") or "").strip())
    args = config.get("args") if isinstance(config.get("args"), list) else []
    request = SandboxLaunchRequest(
        command=command,
        args=[str(a) for a in args],
        config=config,
        hub_id=hub_id,
        tenant_id=tenant_id,
        project_id=project_id,
        actor_id=actor_id,
        tool=tool,
        trace_id=trace_id,
        server_id=server_id,
    )

    if _ADAPTER_OVERRIDE is not None:
        plan = _ADAPTER_OVERRIDE.prepare(request)
        log.info(
            "mcp_stdio_sandbox_prepare override=%s profile=%s",
            getattr(_ADAPTER_OVERRIDE, "name", type(_ADAPTER_OVERRIDE).__name__),
            profile.value,
        )
        return plan

    if (os.getenv("AIHUB_SANDBOX_ADAPTER") or "").strip().lower() == "fake":
        fail = (os.getenv("AIHUB_SANDBOX_FAKE_FAIL") or "").strip() == "1"
        return FakeSandboxAdapter(profile=profile, fail=fail).prepare(request)

    sb = config.get("sandbox") if isinstance(config.get("sandbox"), dict) else {}
    forced = str(sb.get("runtime") or "").strip().lower()

    if profile == ExecutionProfile.PRODUCTION or forced in {"docker", "podman", "container"}:
        if forced in {"trusted_local", "trusted_local_dev", "host"}:
            raise McpRuntimeError(
                "trusted_local_denied",
                "trusted local STDIO cannot be selected in production",
                retryable=False,
            )
        try:
            return DockerSandboxAdapter(profile=profile).prepare(request)
        except McpRuntimeError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise McpRuntimeError(
                "sandbox_unavailable",
                f"sandbox startup failed: {exc}"[:400],
                retryable=False,
            ) from exc

    if _prefer_trusted_local(config, profile):
        return TrustedLocalAdapter(profile=profile).prepare(request)

    if sb.get("image") or config.get("image"):
        try:
            return DockerSandboxAdapter(profile=profile).prepare(request)
        except McpRuntimeError as exc:
            raise McpRuntimeError(
                "sandbox_unavailable",
                exc.error.message,
                retryable=False,
                details=exc.error.details,
            ) from exc

    raise McpRuntimeError(
        "sandbox_unavailable",
        "MCP STDIO requires sandbox.image (production) or "
        "AIHUB_MCP_STDIO_TRUSTED_HOST=1 with AIHUB_EXECUTION_PROFILE=dev|test",
        retryable=False,
        details={"profile": profile.value},
    )


def cleanup_stdio_launch(plan: SandboxLaunchPlan | None) -> None:
    if plan is None:
        return
    if plan.runtime == "docker":
        DockerSandboxAdapter(profile=ExecutionProfile.PRODUCTION).cleanup(plan)
        return
    if plan.runtime == "trusted_local_dev" and plan.workspace_dir:
        shutil.rmtree(plan.workspace_dir, ignore_errors=True)
        return
    if plan.owns_workspace and plan.workspace_dir:
        shutil.rmtree(plan.workspace_dir, ignore_errors=True)
