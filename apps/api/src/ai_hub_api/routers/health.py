from __future__ import annotations

from typing import Any

from ai_hub_core.config import get_settings
from ai_hub_core.db import get_engine
from ai_hub_core.redis_store import get_redis, reset_redis_client
from fastapi import APIRouter, Response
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


@router.get("/livez")
async def livez() -> dict[str, Any]:
    """Process liveness — no dependency checks."""
    return {"status": "ok", "service": "api"}


@router.get("/readyz")
async def readyz(response: Response) -> dict[str, Any]:
    """Readiness — database required; Redis reported."""
    settings = get_settings()
    db_ok, db_msg = await _db_ok()
    redis_msg = _redis_status()
    status = "ok" if db_ok else "not_ready"
    if not db_ok:
        response.status_code = 503
    return {
        "status": status,
        "service": "api",
        "hub_id": settings.hub_id,
        "checks": {"db": db_msg, "redis": redis_msg},
    }


@router.get("/health")
async def health() -> dict[str, Any]:
    settings = get_settings()
    db_ok, db_msg = await _db_ok()
    redis_msg = _redis_status()
    status = "ok" if db_ok else "degraded"
    return {
        "status": status,
        "service": "api",
        "version": "0.1.0",
        "hub_id": settings.hub_id,
        "checks": {"db": db_msg, "redis": redis_msg},
        "worker_task_execution": "arq_run_task",
        "mcp_invoke": "sdk_v2_chat_when_granted",
        "indexer": "clone_analyze_allowlisted",
    }
