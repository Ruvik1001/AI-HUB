"""Trusted local host profile — **development/test only**, explicitly marked.

Allowlist ≠ sandbox. This adapter launches on the host under a supervisor that
enforces process-group kill and wall-clock timeout. It must never be selected
when ``ExecutionProfile.PRODUCTION``.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from ai_hub_mcp_manager.errors import McpRuntimeError
from ai_hub_mcp_manager.sandbox.contracts import (
    SandboxLaunchPlan,
    SandboxLaunchRequest,
    limits_from_config,
)
from ai_hub_mcp_manager.sandbox.credentials import resolve_connector_credentials
from ai_hub_mcp_manager.sandbox.env_scrub import merge_sandbox_env
from ai_hub_mcp_manager.sandbox.profiles import ExecutionProfile, trusted_local_allowed


class TrustedLocalAdapter:
    """Host launch wrapped by ``python -m …sandbox.supervisor``."""

    name = "trusted_local_dev"

    def __init__(self, *, profile: ExecutionProfile):
        self.profile = profile
        if not trusted_local_allowed(profile):
            raise McpRuntimeError(
                "trusted_local_denied",
                "trusted local STDIO is not allowed for this execution profile",
                details={
                    "profile": profile.value,
                    "hint": "set AIHUB_EXECUTION_PROFILE=dev|test and AIHUB_MCP_STDIO_TRUSTED_HOST=1",
                },
            )

    def prepare(self, request: SandboxLaunchRequest) -> SandboxLaunchPlan:
        config = dict(request.config or {})
        limits = limits_from_config(config)
        wall = float(config.get("timeout") or limits.wall_clock_seconds)
        limits = type(limits)(**{**limits.__dict__, "wall_clock_seconds": wall})

        workspace = Path(tempfile.mkdtemp(prefix="aihub-mcp-trusted-"))
        broker_env = resolve_connector_credentials(config)
        env = merge_sandbox_env(
            config_env=config.get("env") if isinstance(config.get("env"), dict) else None,
            broker_env=broker_env,
            extra={
                "AIHUB_SANDBOX": "trusted_local_dev",
                "AIHUB_SANDBOX_WORKSPACE": str(workspace),
                "HOME": str(workspace),
                "TMPDIR": str(workspace),
            },
            inherit_host=True,
        )

        supervisor = [
            sys.executable,
            "-m",
            "ai_hub_mcp_manager.sandbox.supervisor",
            "--timeout",
            str(wall),
            "--stdout-limit",
            str(limits.stdout_bytes),
            "--stderr-limit",
            str(limits.stderr_bytes),
            "--",
            request.command,
            *[str(a) for a in request.args],
        ]
        return SandboxLaunchPlan(
            command=supervisor[0],
            args=supervisor[1:],
            env=env,
            runtime=self.name,
            profile=self.profile.value,
            workspace_dir=workspace,
            network_mode="host",  # honest: no network isolation on trusted local
            limits=limits,
            owns_workspace=True,
            metadata={
                "WARNING": "trusted_local_dev — NOT a production sandbox",
                "hub_id": request.hub_id,
                "tenant_id": request.tenant_id,
                "project_id": request.project_id,
                "actor_id": request.actor_id,
                "tool": request.tool,
                "trace_id": request.trace_id,
                "server_id": request.server_id,
            },
        )

    def cleanup(self, plan: SandboxLaunchPlan) -> None:
        if plan.workspace_dir:
            import shutil

            shutil.rmtree(plan.workspace_dir, ignore_errors=True)
