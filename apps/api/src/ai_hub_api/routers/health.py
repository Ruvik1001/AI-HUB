from __future__ import annotations

from typing import Any

from ai_hub_core.config import get_settings
from ai_hub_core.db import get_engine
from ai_hub_core.redis_store import get_redis, reset_redis_client
from fastapi import APIRouter
from sqlalchemy import text

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, Any]:
    settings = get_settings()
    checks: dict[str, str] = {}
    status = "ok"

    try:
        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["db"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["db"] = f"fail:{type(exc).__name__}"
        status = "degraded"

    reset_redis_client()
    r = get_redis()
    if r is None:
        checks["redis"] = "unavailable"
        # Memory fallback for approvals/lockdown — not fatal for single replica.
    else:
        try:
            r.ping()
            checks["redis"] = "ok"
        except Exception as exc:  # noqa: BLE001
            checks["redis"] = f"fail:{type(exc).__name__}"

    return {
        "status": status,
        "service": "api",
        "version": "0.1.0",
        "hub_id": settings.hub_id,
        "checks": checks,
        "worker_task_execution": "unimplemented",
        "mcp_invoke": "stub",
    }
