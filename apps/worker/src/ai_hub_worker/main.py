from __future__ import annotations

import os
from typing import Any

from arq import cron
from arq.connections import RedisSettings


async def run_task(ctx: dict[str, Any], task_id: str, hub_id: str) -> dict[str, Any]:
    """Task execution is not wired to the DB/orchestrator yet — honest status."""
    _ = ctx
    return {
        "task_id": task_id,
        "hub_id": hub_id,
        "status": "unimplemented",
        "error": "worker_run_task_not_implemented",
        "checkpoint": {},
        "notify_channels": [],
    }


async def extract_memory(ctx: dict[str, Any], conversation_id: str, hub_id: str) -> dict[str, Any]:
    """Nightly memory extract placeholder — returns zero until Phase 6."""
    _ = ctx
    return {
        "conversation_id": conversation_id,
        "hub_id": hub_id,
        "extracted": 0,
        "status": "unimplemented",
    }


async def startup(ctx: dict[str, Any]) -> None:
    ctx["ready"] = True
    ctx["capabilities"] = {
        "run_task": False,
        "extract_memory": False,
    }


class WorkerSettings:
    functions = [run_task, extract_memory]
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    cron_jobs = [cron(extract_memory, hour={3}, minute={0}, unique=False)]  # type: ignore[arg-type]
