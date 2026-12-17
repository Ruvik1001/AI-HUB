from __future__ import annotations

import uuid
from enum import Enum

from ai_hub_core.models import Task
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_tasks.handlers import run_handler


class TaskStatus(str, Enum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_CONFIRMATION = "waiting_confirmation"
    WAITING_APPROVAL = "waiting_approval"
    PAUSED = "paused"
    RETRY = "retry"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class TaskService:
    def __init__(self, session: AsyncSession, hub_id: str, user_id: uuid.UUID):
        self.session = session
        self.hub_id = hub_id
        self.user_id = user_id

    async def create(
        self,
        title: str,
        *,
        agent_id: str | None = None,
        conversation_id: uuid.UUID | None = None,
        needs_confirmation: bool = False,
        handler: str = "echo",
        payload: dict | None = None,
    ) -> Task:
        task = Task(
            hub_id=self.hub_id,
            user_id=self.user_id,
            title=title,
            agent_id=agent_id,
            conversation_id=conversation_id,
            status=TaskStatus.PENDING.value,
            needs_confirmation=needs_confirmation,
            checkpoint={
                "step": 0,
                "attempts": 0,
                "handler": handler,
                "payload": payload or {"message": title},
            },
        )
        self.session.add(task)
        await self.session.flush()
        return task

    async def get(self, task_id: uuid.UUID) -> Task | None:
        result = await self.session.execute(
            select(Task).where(
                Task.id == task_id, Task.hub_id == self.hub_id, Task.user_id == self.user_id
            )
        )
        return result.scalar_one_or_none()

    async def list(self) -> list[Task]:
        result = await self.session.execute(
            select(Task).where(Task.hub_id == self.hub_id, Task.user_id == self.user_id)
        )
        return list(result.scalars().all())

    async def set_status(self, task_id: uuid.UUID, status: TaskStatus, **extra) -> Task | None:
        task = await self.get(task_id)
        if not task:
            return None
        task.status = status.value
        if "checkpoint" in extra:
            task.checkpoint = extra["checkpoint"]
        if "result" in extra:
            task.result = extra["result"]
        await self.session.flush()
        return task

    async def confirm(self, task_id: uuid.UUID) -> Task | None:
        task = await self.get(task_id)
        if not task or task.status != TaskStatus.WAITING_CONFIRMATION.value:
            return None
        task.status = TaskStatus.QUEUED.value
        task.needs_confirmation = False
        await self.session.flush()
        return task

    async def resume_from_checkpoint(self, task_id: uuid.UUID) -> Task | None:
        task = await self.get(task_id)
        if not task:
            return None
        if task.status in {
            TaskStatus.COMPLETED.value,
            TaskStatus.CANCELLED.value,
            TaskStatus.EXPIRED.value,
        }:
            return None
        cp = dict(task.checkpoint or {})
        cp["resumed"] = True
        cp["step"] = int(cp.get("step") or 0) + 1
        cp["attempts"] = int(cp.get("attempts") or 0) + 1
        task.checkpoint = cp
        task.status = TaskStatus.QUEUED.value
        await self.session.flush()
        return task

    async def run_inline(self, task_id: uuid.UUID) -> Task | None:
        """Execute registered handler in-process. Unknown handler → FAILED."""
        task = await self.get(task_id)
        if not task:
            return None
        cp = dict(task.checkpoint or {})
        handler = cp.get("handler")
        payload = dict(cp.get("payload") or {})
        payload.setdefault("title", task.title)
        cp["attempts"] = int(cp.get("attempts") or 0) + 1
        task.status = TaskStatus.RUNNING.value
        task.checkpoint = cp
        await self.session.flush()

        result = await run_handler(handler if isinstance(handler, str) else None, payload)
        cp["step"] = int(cp.get("step") or 0) + 1
        cp["worker"] = "inline"
        task.checkpoint = cp
        task.result = result
        if result.get("ok"):
            task.status = TaskStatus.COMPLETED.value
        else:
            task.status = TaskStatus.FAILED.value
        await self.session.flush()
        return task


async def enqueue_task_job(*, task_id: str, hub_id: str, user_id: str) -> dict:
    """Enqueue ARQ job; returns enqueue meta. Soft-fails fast if Redis down."""
    import os

    try:
        from arq import create_pool
        from arq.connections import RedisSettings
    except ImportError:
        return {"ok": False, "error": "arq_not_installed"}

    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    if os.getenv("AIHUB_SKIP_ARQ", "").strip() in {"1", "true", "yes"}:
        return {"ok": False, "error": "arq_skipped"}
    try:
        settings = RedisSettings.from_dsn(redis_url)
        settings.conn_timeout = 0.3
        pool = await create_pool(settings, retry=0)
        job = await pool.enqueue_job("run_task", task_id, hub_id, user_id)
        await pool.aclose()
        return {"ok": True, "job_id": job.job_id if job else None}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}
