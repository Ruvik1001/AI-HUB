from __future__ import annotations

import os
import uuid
from typing import Any

from ai_hub_core.models import Task
from ai_hub_tasks.service import TaskService, TaskStatus
from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


def _session_factory():
    url = os.getenv("DATABASE_URL", "postgresql+asyncpg://aihub:aihub@localhost:5432/aihub")
    engine = create_async_engine(url, pool_pre_ping=True)
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def run_task(
    ctx: dict[str, Any],
    task_id: str,
    hub_id: str,
    user_id: str | None = None,
) -> dict[str, Any]:
    """Claim + execute via shared TaskService registry. Invalid user_id → fail closed."""
    worker_id = f"arq:{ctx.get('job_id') or uuid.uuid4().hex[:8]}"
    if not user_id:
        return {
            "task_id": task_id,
            "hub_id": hub_id,
            "status": "failed",
            "error": "user_id_required",
        }
    try:
        uid = uuid.UUID(str(user_id))
        tid = uuid.UUID(str(task_id))
    except ValueError:
        return {
            "task_id": task_id,
            "hub_id": hub_id,
            "status": "failed",
            "error": "invalid_ids",
        }

    engine, factory = _session_factory()
    try:
        async with factory() as session:
            claimed = await TaskService.claim(
                session, task_id=tid, hub_id=hub_id, user_id=uid, worker_id=worker_id
            )
            if not claimed:
                # Already completed / leased / missing
                result = await session.execute(
                    select(Task).where(Task.id == tid, Task.hub_id == hub_id, Task.user_id == uid)
                )
                existing = result.scalar_one_or_none()
                return {
                    "task_id": task_id,
                    "hub_id": hub_id,
                    "status": existing.status if existing else "failed",
                    "error": None if existing else "task_not_found_or_not_claimable",
                    "result": existing.result if existing else None,
                }
            await session.commit()
            await TaskService.heartbeat(session, claimed, worker_id=worker_id)
            await session.commit()
            done = await TaskService.execute_claimed(session, claimed, worker_id=worker_id)
            await session.commit()
            return {
                "task_id": task_id,
                "hub_id": hub_id,
                "status": done.status,
                "checkpoint": done.checkpoint,
                "result": done.result,
            }
    except Exception as exc:  # noqa: BLE001
        return {
            "task_id": task_id,
            "hub_id": hub_id,
            "status": "failed",
            "error": f"worker_error:{type(exc).__name__}",
            "detail": str(exc),
        }
    finally:
        await engine.dispose()


async def extract_memory(ctx: dict[str, Any], conversation_id: str, hub_id: str) -> dict[str, Any]:
    """Not implemented — must not report success."""
    _ = ctx
    return {
        "conversation_id": conversation_id,
        "hub_id": hub_id,
        "extracted": 0,
        "ok": False,
        "status": "unimplemented",
        "error": "extract_memory_not_implemented",
    }


async def recover_stale_tasks(ctx: dict[str, Any]) -> dict[str, Any]:
    """Re-queue RUNNING tasks whose lease expired."""
    _ = ctx
    import time

    engine, factory = _session_factory()
    recovered = 0
    try:
        async with factory() as session:
            result = await session.execute(
                select(Task).where(Task.status == TaskStatus.RUNNING.value).limit(100)
            )
            now = time.time()
            for task in result.scalars().all():
                cp = dict(task.checkpoint or {})
                if float(cp.get("lease_until") or 0) <= now:
                    task.status = TaskStatus.RETRY.value
                    cp["stale_requeued"] = True
                    task.checkpoint = cp
                    recovered += 1
            await session.commit()
    finally:
        await engine.dispose()
    return {"ok": True, "recovered": recovered}


async def startup(ctx: dict[str, Any]) -> None:
    ctx["ready"] = True
    ctx["capabilities"] = {
        "run_task": True,
        "extract_memory": False,
        "recover_stale_tasks": True,
    }
    try:
        from ai_hub_core.redis_store import get_redis

        r = get_redis()
        if r:
            r.setex("aihub:worker:heartbeat", 60, "1")
    except Exception:  # noqa: BLE001
        pass


class WorkerSettings:
    functions = [run_task, extract_memory, recover_stale_tasks]
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    cron_jobs = [
        cron(recover_stale_tasks, minute={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55}, unique=True),  # type: ignore[arg-type]
    ]
