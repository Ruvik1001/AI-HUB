from __future__ import annotations

import os
import time
import uuid
from typing import Any

from ai_hub_core.models import Task
from ai_hub_tasks.concurrency import fair_pick_queued
from ai_hub_tasks.metrics import collect_job_metrics
from ai_hub_tasks.outbox import dispatch_outbox_to_arq
from ai_hub_tasks.reconciliation import recover_expired_leases, scan_anomalies
from ai_hub_tasks.service import TaskService, TaskStatus, enqueue_task_job
from ai_hub_tasks.shutdown import SHUTDOWN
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
    if not SHUTDOWN.accept_intake():
        return {
            "task_id": task_id,
            "hub_id": hub_id,
            "status": "deferred",
            "error": "worker_shutting_down",
            "retryable": True,
        }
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

    SHUTDOWN.track(task_id)
    engine, factory = _session_factory()
    try:
        async with factory() as session:
            claimed = await TaskService.claim(
                session, task_id=tid, hub_id=hub_id, user_id=uid, worker_id=worker_id
            )
            if not claimed:
                result = await session.execute(
                    select(Task).where(Task.id == tid, Task.hub_id == hub_id, Task.user_id == uid)
                )
                existing = result.scalar_one_or_none()
                await session.commit()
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
                "cancel_requested": bool(done.cancel_requested),
                "cancel_mode": done.cancel_mode,
            }
    except Exception as exc:  # noqa: BLE001
        # Leave lease; reconciliation recovers after expiry — do not fake COMPLETED
        return {
            "task_id": task_id,
            "hub_id": hub_id,
            "status": "failed",
            "error": f"worker_error:{type(exc).__name__}",
            "detail": str(exc),
            "retryable": True,
            "note": "lease_preserved_until_expiry",
        }
    finally:
        SHUTDOWN.untrack(task_id)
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
    """Re-queue RUNNING tasks whose lease expired + dispatch outbox + anomaly scan."""
    _ = ctx
    engine, factory = _session_factory()
    try:
        async with factory() as session:
            recovered = await recover_expired_leases(session)
            # Re-enqueue via outbox so RETRY is not stranded without ARQ message
            for task in recovered:
                if task.status == TaskStatus.RETRY.value:
                    from ai_hub_tasks.outbox import enqueue_outbox

                    await enqueue_outbox(
                        session,
                        hub_id=task.hub_id,
                        aggregate_id=str(task.id),
                        event_type="task.enqueue",
                        payload={
                            "task_id": str(task.id),
                            "hub_id": task.hub_id,
                            "user_id": str(task.user_id),
                        },
                    )
            await session.commit()

            async with factory() as session2:
                dispatch = await dispatch_outbox_to_arq(session2, enqueue_fn=enqueue_task_job)
                await session2.commit()

            async with factory() as session3:
                anomalies = await scan_anomalies(session3)
                metrics = await collect_job_metrics(session3)

            # Fair scheduler: nudge due queued/retry jobs into outbox if stranded
            async with factory() as session4:
                due = await fair_pick_queued(session4, limit=20, now=time.time())
                nudged = 0
                for task in due:
                    from ai_hub_tasks.outbox import enqueue_outbox

                    await enqueue_outbox(
                        session4,
                        hub_id=task.hub_id,
                        aggregate_id=str(task.id),
                        event_type="task.enqueue",
                        payload={
                            "task_id": str(task.id),
                            "hub_id": task.hub_id,
                            "user_id": str(task.user_id),
                        },
                    )
                    nudged += 1
                await session4.commit()

            return {
                "ok": True,
                "recovered": len(recovered),
                "dispatch": dispatch,
                "anomalies": anomalies,
                "metrics": metrics,
                "fair_nudged": nudged,
            }
    finally:
        await engine.dispose()


async def startup(ctx: dict[str, Any]) -> None:
    ctx["ready"] = True
    ctx["capabilities"] = {
        "run_task": True,
        "extract_memory": False,
        "recover_stale_tasks": True,
        "outbox_dispatch": True,
        "reconciliation": True,
    }
    try:
        from ai_hub_core.redis_store import get_redis

        r = get_redis()
        if r:
            r.setex("aihub:worker:heartbeat", 60, "1")
    except Exception:  # noqa: BLE001
        pass


async def shutdown(ctx: dict[str, Any]) -> None:
    _ = ctx
    await SHUTDOWN.drain(timeout_sec=float(os.getenv("AIHUB_WORKER_DRAIN_SEC", "30")))


class WorkerSettings:
    functions = [run_task, extract_memory, recover_stale_tasks]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    cron_jobs = [
        cron(recover_stale_tasks, minute={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55}, unique=True),  # type: ignore[arg-type]
    ]
