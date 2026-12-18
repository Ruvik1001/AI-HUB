"""Versioned, parameterized, allowlisted runbooks — never free-form shell/SSH."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from ai_hub_ops.schema import ActionLevel


@dataclass(frozen=True)
class Runbook:
    id: str
    version: str
    title: str
    action_level: ActionLevel
    params_schema: dict[str, Any]
    timeout_sec: float
    max_attempts: int
    requires_approval: bool
    rollback_id: str | None = None
    description: str = ""


@dataclass
class RunbookResult:
    ok: bool
    runbook_id: str
    version: str
    action: str
    evidence: list[dict[str, Any]] = field(default_factory=list)
    compensation: dict[str, Any] | None = None
    error: str | None = None
    duration_ms: float = 0.0


Handler = Callable[[dict[str, Any], dict[str, Any]], RunbookResult]


def _diag_read(params: dict[str, Any], ctx: dict[str, Any]) -> RunbookResult:
    """L0: gather health snapshot (simulated observables)."""
    health = dict(ctx.get("health") or {})
    return RunbookResult(
        ok=True,
        runbook_id="diag.health_snapshot",
        version="1.0.0",
        action="read_health",
        evidence=[
            {"id": "health", "type": "metric", "data": health},
            {"id": "recent_deploy", "type": "deploy", "data": ctx.get("recent_deploy")},
        ],
    )


def _restart_worker_pool(params: dict[str, Any], ctx: dict[str, Any]) -> RunbookResult:
    """L1 reversible: scale/restart allowlisted worker pool (simulated)."""
    pool = str(params.get("pool") or "default")
    if pool not in {"default", "api-workers", "ingest"}:
        return RunbookResult(
            ok=False,
            runbook_id="remediate.restart_worker_pool",
            version="1.0.0",
            action="restart_pool",
            error="pool_not_allowlisted",
        )
    # Simulate success unless ctx forces failure
    if ctx.get("force_runbook_fail"):
        return RunbookResult(
            ok=False,
            runbook_id="remediate.restart_worker_pool",
            version="1.0.0",
            action="restart_pool",
            error="forced_fail",
            compensation={"rollback_id": "remediate.rollback_worker_pool"},
        )
    return RunbookResult(
        ok=True,
        runbook_id="remediate.restart_worker_pool",
        version="1.0.0",
        action="restart_pool",
        evidence=[{"id": "restart", "type": "action", "pool": pool, "at": time.time()}],
        compensation={"rollback_id": "remediate.rollback_worker_pool", "pool": pool},
    )


def _rollback_worker_pool(params: dict[str, Any], ctx: dict[str, Any]) -> RunbookResult:
    if ctx.get("force_rollback_fail"):
        return RunbookResult(
            ok=False,
            runbook_id="remediate.rollback_worker_pool",
            version="1.0.0",
            action="rollback_pool",
            error="rollback_failed",
        )
    return RunbookResult(
        ok=True,
        runbook_id="remediate.rollback_worker_pool",
        version="1.0.0",
        action="rollback_pool",
        evidence=[{"id": "rollback", "type": "action", "pool": params.get("pool"), "at": time.time()}],
    )


def _open_fix_pr(params: dict[str, Any], ctx: dict[str, Any]) -> RunbookResult:
    """L2: propose PR in isolated branch (no merge)."""
    return RunbookResult(
        ok=True,
        runbook_id="improve.open_fix_pr",
        version="1.0.0",
        action="open_pr",
        evidence=[
            {
                "id": "pr",
                "type": "pr",
                "branch": params.get("branch") or "ops/auto-fix",
                "merged": False,
                "url": "https://example.local/pr/sim",
            }
        ],
    )


def _deploy_with_approval(params: dict[str, Any], ctx: dict[str, Any]) -> RunbookResult:
    if not ctx.get("approved"):
        return RunbookResult(
            ok=False,
            runbook_id="deploy.rollout",
            version="1.0.0",
            action="deploy",
            error="approval_required",
        )
    return RunbookResult(
        ok=True,
        runbook_id="deploy.rollout",
        version="1.0.0",
        action="deploy",
        evidence=[{"id": "deploy", "type": "deploy", "version": params.get("version")}],
    )


CATALOG: dict[str, Runbook] = {
    "diag.health_snapshot": Runbook(
        id="diag.health_snapshot",
        version="1.0.0",
        title="Read-only health snapshot",
        action_level=ActionLevel.L0,
        params_schema={"type": "object", "properties": {}},
        timeout_sec=15,
        max_attempts=5,
        requires_approval=False,
        description="Collect health/deploy context — no side effects",
    ),
    "remediate.restart_worker_pool": Runbook(
        id="remediate.restart_worker_pool",
        version="1.0.0",
        title="Restart allowlisted worker pool",
        action_level=ActionLevel.L1,
        params_schema={
            "type": "object",
            "properties": {"pool": {"type": "string", "enum": ["default", "api-workers", "ingest"]}},
            "required": ["pool"],
        },
        timeout_sec=60,
        max_attempts=2,
        requires_approval=False,
        rollback_id="remediate.rollback_worker_pool",
        description="Reversible restart within blast-radius allowlist",
    ),
    "remediate.rollback_worker_pool": Runbook(
        id="remediate.rollback_worker_pool",
        version="1.0.0",
        title="Rollback worker pool restart",
        action_level=ActionLevel.L1,
        params_schema={"type": "object", "properties": {"pool": {"type": "string"}}},
        timeout_sec=60,
        max_attempts=1,
        requires_approval=False,
    ),
    "improve.open_fix_pr": Runbook(
        id="improve.open_fix_pr",
        version="1.0.0",
        title="Open isolated fix PR (no merge)",
        action_level=ActionLevel.L2,
        params_schema={"type": "object", "properties": {"branch": {"type": "string"}}},
        timeout_sec=120,
        max_attempts=1,
        requires_approval=False,
        description="Cannot merge/deploy; cannot change policy/secrets",
    ),
    "deploy.rollout": Runbook(
        id="deploy.rollout",
        version="1.0.0",
        title="Deploy rollout",
        action_level=ActionLevel.L3,
        params_schema={"type": "object", "properties": {"version": {"type": "string"}}},
        timeout_sec=300,
        max_attempts=1,
        requires_approval=True,
        description="Human approval required",
    ),
}

HANDLERS: dict[str, Handler] = {
    "diag.health_snapshot": _diag_read,
    "remediate.restart_worker_pool": _restart_worker_pool,
    "remediate.rollback_worker_pool": _rollback_worker_pool,
    "improve.open_fix_pr": _open_fix_pr,
    "deploy.rollout": _deploy_with_approval,
}


def get_runbook(runbook_id: str) -> Runbook | None:
    return CATALOG.get(runbook_id)


def execute_runbook(
    runbook_id: str,
    params: dict[str, Any],
    *,
    ctx: dict[str, Any],
    allowed_level: ActionLevel,
) -> RunbookResult:
    rb = CATALOG.get(runbook_id)
    handler = HANDLERS.get(runbook_id)
    if not rb or not handler:
        return RunbookResult(ok=False, runbook_id=runbook_id, version="?", action="unknown", error="unknown_runbook")
    order = [ActionLevel.L0, ActionLevel.L1, ActionLevel.L2, ActionLevel.L3, ActionLevel.L4]
    if order.index(rb.action_level) > order.index(allowed_level):
        return RunbookResult(
            ok=False,
            runbook_id=runbook_id,
            version=rb.version,
            action="denied",
            error=f"action_level_exceeded:{rb.action_level.value}>{allowed_level.value}",
        )
    if rb.requires_approval and not ctx.get("approved"):
        return RunbookResult(
            ok=False,
            runbook_id=runbook_id,
            version=rb.version,
            action="denied",
            error="approval_required",
        )
    t0 = time.time()
    result = handler(params or {}, ctx or {})
    result.duration_ms = (time.time() - t0) * 1000
    result.version = rb.version
    return result


def list_runbooks() -> list[dict[str, Any]]:
    return [
        {
            "id": r.id,
            "version": r.version,
            "title": r.title,
            "action_level": r.action_level.value,
            "requires_approval": r.requires_approval,
            "rollback_id": r.rollback_id,
            "description": r.description,
        }
        for r in CATALOG.values()
    ]
