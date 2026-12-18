"""In-process fake sandbox for unit tests (never used in production)."""

from __future__ import annotations

from ai_hub_mcp_manager.errors import McpRuntimeError
from ai_hub_mcp_manager.sandbox.contracts import (
    SandboxLaunchPlan,
    SandboxLaunchRequest,
    limits_from_config,
)
from ai_hub_mcp_manager.sandbox.env_scrub import merge_sandbox_env
from ai_hub_mcp_manager.sandbox.profiles import ExecutionProfile


class FakeSandboxAdapter:
    """Records requests; can be configured to fail closed."""

    name = "fake"

    def __init__(self, *, profile: ExecutionProfile, fail: bool = False):
        self.profile = profile
        self.fail = fail
        self.last_request: SandboxLaunchRequest | None = None

    def prepare(self, request: SandboxLaunchRequest) -> SandboxLaunchPlan:
        self.last_request = request
        if self.fail:
            raise McpRuntimeError(
                "sandbox_unavailable",
                "fake sandbox forced failure",
                retryable=False,
            )
        limits = limits_from_config(request.config)
        env = merge_sandbox_env(
            config_env=request.config.get("env") if isinstance(request.config.get("env"), dict) else None,
            inherit_host=False,
            extra={"AIHUB_SANDBOX": "fake"},
        )
        return SandboxLaunchPlan(
            command=request.command,
            args=list(request.args),
            env=env,
            runtime=self.name,
            profile=self.profile.value,
            limits=limits,
            metadata={"fake": True},
        )

    def cleanup(self, plan: SandboxLaunchPlan) -> None:
        return
