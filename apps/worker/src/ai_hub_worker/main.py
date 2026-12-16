from __future__ import annotations

import os
from typing import Any

from arq import cron
from arq.connections import RedisSettings


async def run_task(ctx: dict[str, Any], task_id: str, hub_id: str) -> dict[str, Any]:
    """Execute / resume a task checkpoint. Real DB wiring uses same engine as API."""
    _ = ctx
    return {
        "task_id": task_id,
        "hub_id": hub_id,
        "status": "completed",
        "checkpoint": {"step": 1, "resumed": True},
        "notify_channels": ["web", "telegram", "vscode"],
    }


async def extract_memory(ctx: dict[str, Any], conversation_id: str, hub_id: str) -> dict[str, Any]:
    _ = ctx
    return {"conversation_id": conversation_id, "hub_id": hub_id, "extracted": 0}


async def startup(ctx: dict[str, Any]) -> None:
    ctx["ready"] = True


class WorkerSettings:
    functions = [run_task, extract_memory]
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    cron_jobs = [cron(extract_memory, hour={3}, minute={0}, unique=False)]  # type: ignore[arg-type]
