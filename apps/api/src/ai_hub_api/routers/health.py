from __future__ import annotations

import os
from typing import Any

from ai_hub_core.config import get_settings
from ai_hub_core.db import get_engine
from ai_hub_core.observability.alerts import ALERTS
from ai_hub_core.observability.context import current_context, deployment_version
from ai_hub_core.observability.cost import cost_rollup_by_provider
from ai_hub_core.observability.metrics import METRICS
from ai_hub_core.observability.tracing import recent_spans
from ai_hub_core.redis_store import get_redis, reset_redis_client
from ai_hub_core.tenancy import production_profile
from fastapi import APIRouter, Query, Response
from sqlalchemy import text

router = APIRouter(tags=["health"])


async def _db_ok() -> tuple[bool, str]:
    try:
        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True, "ok"
    except Exception as exc:  # noqa: BLE001
        return False, f"fail:{type(exc).__name__}"


def _redis_status() -> str:
    reset_redis_client()
    r = get_redis()
    if r is None:
        return "unavailable"
    try:
        r.ping()
        return "ok"
    except Exception as exc:  # noqa: BLE001
        return f"fail:{type(exc).__name__}"


def _worker_heartbeat() -> str:
    r = get_redis()
    if r is None:
        return "unknown"
    try:
        return "ok" if r.get("aihub:worker:heartbeat") else "missing"
    except Exception as exc:  # noqa: BLE001
        return f"fail:{type(exc).__name__}"


@router.get("/livez")
async def livez() -> dict[str, Any]:
    """Process liveness — no dependency checks (do not restart on external blips)."""
    return {
        "status": "ok",
        "service": "api",
        "deployment_version": deployment_version(),
    }


@router.get("/startup")
@router.get("/startupz")
async def startupz(response: Response) -> dict[str, Any]:
    """Startup probe — DB must accept connections before traffic (migrations assumed applied).

    Unlike readyz, Redis/worker are informational only and do not fail the probe.
    Kubernetes: use as startupProbe; do not use for liveness.
    """
    settings = get_settings()
    db_ok, db_msg = await _db_ok()
    if db_ok:
        try:
            from ai_hub_core.db import get_engine
            from ai_hub_core.observability.metrics import set_db_pool

            eng = get_engine()
            pool = getattr(eng.sync_engine, "pool", None)
            if pool is not None:
                checked = int(getattr(pool, "checkedout", lambda: 0)())
                size = int(getattr(pool, "size", lambda: 0)())
                set_db_pool(checked_out=checked, size=size, service="api")
        except Exception:  # noqa: BLE001
            pass
    status = "ok" if db_ok else "starting"
    if not db_ok:
        response.status_code = 503
    return {
        "status": status,
        "service": "api",
        "hub_id": settings.hub_id,
        "deployment_version": deployment_version(),
        "checks": {
            "db": db_msg,
            "redis": _redis_status(),
            "note": "startup requires db only; redis/worker soft",
        },
    }


@router.get("/readyz")
async def readyz(response: Response) -> dict[str, Any]:
    """Readiness — DB always required.

    Production profile (``AIHUB_EXECUTION_PROFILE=production|prod``): Redis and
    worker heartbeat are also required so traffic is not accepted without a
    durable queue path (G-P1-05). ``/livez`` stays dependency-free.

    Escape hatches (break-glass only):
    - ``AIHUB_READYZ_SOFT_REDIS=1`` — Redis informational
    - ``AIHUB_READYZ_SOFT_WORKER=1`` — worker heartbeat informational
    """
    settings = get_settings()
    db_ok, db_msg = await _db_ok()
    redis_msg = _redis_status()
    worker_msg = _worker_heartbeat()
    soft_redis = os.getenv("AIHUB_READYZ_SOFT_REDIS", "").lower() in {"1", "true", "yes"}
    soft_worker = os.getenv("AIHUB_READYZ_SOFT_WORKER", "").lower() in {"1", "true", "yes"}
    strict = production_profile()
    redis_required = strict and not soft_redis
    worker_required = strict and not soft_worker
    redis_ok = (not redis_required) or redis_msg == "ok"
    worker_ok = (not worker_required) or worker_msg == "ok"
    ready = db_ok and redis_ok and worker_ok
    status = "ok" if ready else "not_ready"
    if not ready:
        response.status_code = 503
    return {
        "status": status,
        "service": "api",
        "hub_id": settings.hub_id,
        "deployment_version": deployment_version(),
        "profile": "production" if strict else "non_production",
        "checks": {
            "db": db_msg,
            "redis": redis_msg,
            "worker_heartbeat": worker_msg,
            "redis_required": redis_required,
            "worker_required": worker_required,
        },
    }


@router.get("/health")
async def health() -> dict[str, Any]:
    settings = get_settings()
    db_ok, db_msg = await _db_ok()
    redis_msg = _redis_status()
    status = "ok" if db_ok else "degraded"
    ctx = current_context()
    return {
        "status": status,
        "service": "api",
        "version": deployment_version(),
        "deployment_version": deployment_version(),
        "hub_id": settings.hub_id,
        "trace_id": ctx.trace_id if ctx else None,
        "checks": {
            "db": db_msg,
            "redis": redis_msg,
            "worker_heartbeat": _worker_heartbeat(),
        },
        "worker_task_execution": "arq_run_task",
        "mcp_invoke": "sdk_v2_chat_when_granted",
        "indexer": "clone_analyze_allowlisted",
    }


@router.get("/metrics")
async def metrics() -> Response:
    """Prometheus text exposition — low-cardinality labels only."""
    return Response(content=METRICS.prometheus_text(), media_type="text/plain; version=0.0.4")


@router.get("/api/v1/observability/snapshot")
async def observability_snapshot(
    trace_id: str | None = Query(default=None),
) -> dict[str, Any]:
    """Operator diagnostics snapshot (no prompt/secret bodies)."""
    from ai_hub_core.observability.slo import slo_report

    return {
        "deployment_version": deployment_version(),
        "metrics": METRICS.snapshot(),
        "slo": slo_report(),
        "cost_by_provider": cost_rollup_by_provider(),
        "active_alerts": ALERTS.active_alerts(),
        "spans": recent_spans(trace_id=trace_id, limit=50),
    }
