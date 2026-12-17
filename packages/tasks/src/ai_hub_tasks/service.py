from __future__ import annotations

import os
import time
import uuid
from enum import Enum

from ai_hub_core.models import Task
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_tasks.handlers import HANDLERS, run_handler

LEASE_SEC = int(os.getenv("AIHUB_TASK_LEASE_SEC", "120"))
MAX_ATTEMPTS = int(os.getenv("AIHUB_TASK_MAX_ATTEMPTS", "5"))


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
        idempotency_key: str | None = None,
    ) -> Task:
        if handler not in HANDLERS:
            raise ValueError(f"unknown_handler:{handler}; registered={sorted(HANDLERS)}")
        task = Task(
            hub_id=self.hub_id,
            user_id=self.user_id,
            title=title,
            agent_id=agent_id,
            conversation_id=conversation_id,
            status=(
                TaskStatus.WAITING_CONFIRMATION.value
                if needs_confirmation
                else TaskStatus.PENDING.value
            ),
            needs_confirmation=needs_confirmation,
            checkpoint={
                "step": 0,
                "attempts": 0,
                "handler": handler,
                "payload": payload or {"message": title},
                "idempotency_key": idempotency_key or str(uuid.uuid4()),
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

    async def queue(self, task_id: uuid.UUID) -> Task | None:
        """Mark pending/retry/paused as queued for worker pickup."""
        task = await self.get(task_id)
        if not task:
            return None
        if task.status in {
            TaskStatus.COMPLETED.value,
            TaskStatus.CANCELLED.value,
            TaskStatus.EXPIRED.value,
            TaskStatus.RUNNING.value,
        }:
            return None
        if task.status == TaskStatus.WAITING_CONFIRMATION.value:
            return None
        task.status = TaskStatus.QUEUED.value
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
        task.checkpoint = cp
        task.status = TaskStatus.QUEUED.value
        await self.session.flush()
        return task

    @staticmethod
    async def claim(
        session: AsyncSession,
        *,
        task_id: uuid.UUID,
        hub_id: str,
        user_id: uuid.UUID | None,
        worker_id: str,
    ) -> Task | None:
        """Atomic claim: only QUEUED/RETRY (or expired RUNNING lease) → RUNNING."""
        if user_id is None:
            raise ValueError("user_id_required")
        now = time.time()
        result = await session.execute(
            select(Task)
            .where(Task.id == task_id, Task.hub_id == hub_id, Task.user_id == user_id)
            .with_for_update()
        )
        task = result.scalar_one_or_none()
        if not task:
            return None
        # Idempotency: already completed for this key → do not re-execute
        if task.status == TaskStatus.COMPLETED.value:
            return None
        cp = dict(task.checkpoint or {})
        lease_until = float(cp.get("lease_until") or 0)
        if task.status == TaskStatus.RUNNING.value and lease_until > now:
            return None  # still leased
        if task.status not in {
            TaskStatus.QUEUED.value,
            TaskStatus.RETRY.value,
            TaskStatus.PENDING.value,
            TaskStatus.RUNNING.value,  # only if lease expired
        }:
            return None
        if task.status == TaskStatus.RUNNING.value and lease_until <= now:
            cp["recovered_stale_lease"] = True
        attempts = int(cp.get("attempts") or 0) + 1
        if attempts > MAX_ATTEMPTS:
            task.status = TaskStatus.FAILED.value
            task.result = {"ok": False, "error": "max_attempts_exceeded", "attempts": attempts}
            task.checkpoint = cp
            await session.flush()
            return None
        cp["attempts"] = attempts
        cp["lease_owner"] = worker_id
        cp["lease_until"] = now + LEASE_SEC
        cp["heartbeat_at"] = now
        task.checkpoint = cp
        task.status = TaskStatus.RUNNING.value
        await session.flush()
        return task

    @staticmethod
    async def heartbeat(session: AsyncSession, task: Task, *, worker_id: str) -> bool:
        cp = dict(task.checkpoint or {})
        if cp.get("lease_owner") != worker_id:
            return False
        now = time.time()
        cp["heartbeat_at"] = now
        cp["lease_until"] = now + LEASE_SEC
        task.checkpoint = cp
        await session.flush()
        return True

    @staticmethod
    async def execute_claimed(session: AsyncSession, task: Task, *, worker_id: str) -> Task:
        """Run registered handler for an already-claimed task. Same path for worker/inline."""
        cp = dict(task.checkpoint or {})
        if cp.get("lease_owner") != worker_id:
            raise PermissionError("lease_mismatch")
        handler = cp.get("handler")
        payload = dict(cp.get("payload") or {})
        payload.setdefault("title", task.title)
        try:
            result = await run_handler(handler if isinstance(handler, str) else None, payload)
        except Exception as exc:  # noqa: BLE001
            result = {"ok": False, "error": f"handler_exception:{type(exc).__name__}", "detail": str(exc)}
        cp["step"] = int(cp.get("step") or 0) + 1
        cp["worker"] = worker_id
        cp.pop("lease_until", None)
        task.checkpoint = cp
        task.result = result
        if result.get("ok"):
            task.status = TaskStatus.COMPLETED.value
        else:
            attempts = int(cp.get("attempts") or 0)
            retryable = result.get("retryable") is True and attempts < MAX_ATTEMPTS
            task.status = TaskStatus.RETRY.value if retryable else TaskStatus.FAILED.value
        await session.flush()
        return task

    async def run_inline(self, task_id: uuid.UUID, *, worker_id: str = "inline") -> Task | None:
        """Dev/test only: claim + execute in-process using the same registry as ARQ."""
        task = await self.claim(
            self.session,
            task_id=task_id,
            hub_id=self.hub_id,
            user_id=self.user_id,
            worker_id=worker_id,
        )
        if not task:
            return None
        return await self.execute_claimed(self.session, task, worker_id=worker_id)


async def enqueue_task_job(*, task_id: str, hub_id: str, user_id: str) -> dict:
    """Enqueue ARQ job. Does not claim success if Redis/ARQ unavailable."""
    try:
        from arq import create_pool
        from arq.connections import RedisSettings
    except ImportError:
        return {"ok": False, "error": "arq_not_installed"}

    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    if os.getenv("AIHUB_SKIP_ARQ", "").strip() in {"1", "true", "yes"}:
        return {"ok": False, "error": "arq_skipped"}
    if not user_id:
        return {"ok": False, "error": "user_id_required"}
    try:
        settings = RedisSettings.from_dsn(redis_url)
        settings.conn_timeout = 0.5
        pool = await create_pool(settings, retry=0)
        job = await pool.enqueue_job("run_task", task_id, hub_id, user_id)
        await pool.aclose()
        return {"ok": True, "job_id": job.job_id if job else None}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def allow_inline_execution() -> bool:
    """Inline path only for tests/dev — never implied production success."""
    return os.getenv("AIHUB_ALLOW_INLINE_TASKS", "").strip() in {"1", "true", "yes"}
