from __future__ import annotations

import os
import uuid
from typing import Any

from ai_hub_core.models import Task
from ai_hub_tasks.handlers import run_handler
from ai_hub_tasks.service import TaskStatus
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
    """Load task, run registered handler, persist result. Never fake COMPLETED."""
    _ = ctx
    engine, factory = _session_factory()
    try:
        async with factory() as session:
            try:
                tid = uuid.UUID(str(task_id))
            except ValueError:
                return {
                    "task_id": task_id,
                    "hub_id": hub_id,
                    "status": "failed",
                    "error": "invalid_task_id",
                }
            q = select(Task).where(Task.id == tid, Task.hub_id == hub_id)
            if user_id:
                try:
                    q = q.where(Task.user_id == uuid.UUID(str(user_id)))
                except ValueError:
                    pass
            try:
                result = await session.execute(q)
                task = result.scalar_one_or_none()
            except Exception as exc:  # noqa: BLE001
                return {
                    "task_id": task_id,
                    "hub_id": hub_id,
                    "status": "failed",
                    "error": f"db_error:{type(exc).__name__}",
                }
            if not task:
                return {
                    "task_id": task_id,
                    "hub_id": hub_id,
                    "status": "failed",
                    "error": "task_not_found",
                }

            cp = dict(task.checkpoint or {})
            handler = cp.get("handler")
            payload = dict(cp.get("payload") or {})
            payload.setdefault("title", task.title)
            cp["attempts"] = int(cp.get("attempts") or 0) + 1
            task.status = TaskStatus.RUNNING.value
            task.checkpoint = cp
            await session.commit()

            out = await run_handler(handler if isinstance(handler, str) else None, payload)
            cp["step"] = int(cp.get("step") or 0) + 1
            cp["worker"] = "arq"
            task.checkpoint = cp
            task.result = out
            task.status = (
                TaskStatus.COMPLETED.value if out.get("ok") else TaskStatus.FAILED.value
            )
            await session.commit()
            return {
                "task_id": task_id,
                "hub_id": hub_id,
                "status": task.status,
                "checkpoint": task.checkpoint,
                "result": task.result,
            }
    finally:
        await engine.dispose()


async def extract_memory(ctx: dict[str, Any], conversation_id: str, hub_id: str) -> dict[str, Any]:
    _ = ctx
    return {
        "conversation_id": conversation_id,
        "hub_id": hub_id,
        "extracted": 0,
        "status": "noop",
        "ok": True,
    }


async def startup(ctx: dict[str, Any]) -> None:
    ctx["ready"] = True
    ctx["capabilities"] = {"run_task": True, "handlers": ["echo", "http_health", "fail"]}
    try:
        from ai_hub_core.redis_store import get_redis

        r = get_redis()
        if r:
            r.setex("aihub:worker:heartbeat", 60, "1")
    except Exception:  # noqa: BLE001
        pass


class WorkerSettings:
    functions = [run_task, extract_memory]
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    cron_jobs = [cron(extract_memory, hour={3}, minute={0}, unique=False)]  # type: ignore[arg-type]
