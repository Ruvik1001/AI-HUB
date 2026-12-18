"""Execution profiles for process launch (dev / test / production)."""

from __future__ import annotations

import os
from enum import Enum


class ExecutionProfile(str, Enum):
    """Where untrusted code may run.

    - ``production``: container/microVM/OS sandbox only; fail closed if unavailable.
    - ``test``: same fail-closed default; trusted host only with explicit opt-in.
    - ``dev``: trusted host allowed only with ``AIHUB_MCP_STDIO_TRUSTED_HOST=1``.
    """

    PRODUCTION = "production"
    TEST = "test"
    DEV = "dev"


_TRUSTED_HOST_TRUTHY = frozenset({"1", "true", "yes", "on"})


def resolve_execution_profile(*, config: dict | None = None) -> ExecutionProfile:
    """Resolve profile from config override, then env, defaulting to production."""
    cfg = config or {}
    raw = (
        (cfg.get("sandbox") or {}).get("execution_profile")
        if isinstance(cfg.get("sandbox"), dict)
        else None
    )
    raw = raw or cfg.get("execution_profile") or os.getenv("AIHUB_EXECUTION_PROFILE") or "production"
    key = str(raw).strip().lower()
    if key in {"prod", "production"}:
        return ExecutionProfile.PRODUCTION
    if key in {"test", "testing", "ci"}:
        return ExecutionProfile.TEST
    if key in {"dev", "development", "local"}:
        return ExecutionProfile.DEV
    return ExecutionProfile.PRODUCTION


def trusted_host_explicitly_enabled() -> bool:
    """True only when operator set the dangerous opt-in flag."""
    return (os.getenv("AIHUB_MCP_STDIO_TRUSTED_HOST") or "").strip().lower() in _TRUSTED_HOST_TRUTHY


def trusted_local_allowed(profile: ExecutionProfile) -> bool:
    """Host process launch for MCP STDIO — never in production."""
    if profile == ExecutionProfile.PRODUCTION:
        return False
    return trusted_host_explicitly_enabled()
