"""Durable task service — claim/lease, cancel, retry, outbox, idempotency."""

from __future__ import annotations

import os
import time
import uuid
from typing import Any

from ai_hub_core.models import Task
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_tasks.backoff import next_run_at
from ai_hub_tasks.concurrency import can_claim_for_tenant
from ai_hub_tasks.errors import classify_result
from ai_hub_tasks.handlers import HANDLERS, run_handler
from ai_hub_tasks.outbox import enqueue_outbox
from ai_hub_tasks.state_machine import CLAIMABLE, TERMINAL, TaskStatus, assert_transition

LEASE_SEC = int(os.getenv("AIHUB_TASK_LEASE_SEC", "120"))
MAX_ATTEMPTS = int(os.getenv("AIHUB_TASK_MAX_ATTEMPTS", "5"))


def _sync_lease_columns(task: Task, cp: dict[str, Any]) -> None:
    task.lease_owner = cp.get("lease_owner")
    lu = cp.get("lease_until")
    task.lease_until = float(lu) if lu is not None else None
    task.attempts = int(cp.get("attempts") or task.attempts or 0)
    if cp.get("idempotency_key") and not task.idempotency_key:
        task.idempotency_key = str(cp["idempotency_key"])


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
        deadline_at: float | None = None,
        max_attempts: int | None = None,
    ) -> Task:
        if handler not in HANDLERS:
            raise ValueError(f"unknown_handler:{handler}; registered={sorted(HANDLERS)}")
        key = idempotency_key or str(uuid.uuid4())
        # Dedup create by hub + idempotency_key
        existing = await self.session.execute(
            select(Task).where(Task.hub_id == self.hub_id, Task.idempotency_key == key)
        )
        prior = existing.scalar_one_or_none()
        if prior:
            return prior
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
            idempotency_key=key,
            max_attempts=int(max_attempts or MAX_ATTEMPTS),
            deadline_at=deadline_at,
            checkpoint={
                "step": 0,
                "attempts": 0,
                "handler": handler,
                "payload": payload or {"message": title},
                "idempotency_key": key,
                "resume_safe": True,
            },
        )
        self.session.add(task)
        await self.session.flush()
        await enqueue_outbox(
            self.session,
            hub_id=self.hub_id,
            aggregate_id=str(task.id),
            event_type="task.created",
            payload={
                "task_id": str(task.id),
                "hub_id": self.hub_id,
                "user_id": str(self.user_id),
                "status": task.status,
            },
        )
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
        assert_transition(task.status, status.value)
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
        task.queued_at = time.time()
        await self.session.flush()
        await self._outbox_enqueue_run(task)
        return task

    async def queue(self, task_id: uuid.UUID) -> Task | None:
        task = await self.get(task_id)
        if not task:
            return None
        if task.status in TERMINAL | {TaskStatus.RUNNING.value}:
            return None
        if task.status == TaskStatus.WAITING_CONFIRMATION.value:
            return None
        assert_transition(task.status, TaskStatus.QUEUED.value)
        task.status = TaskStatus.QUEUED.value
        task.queued_at = time.time()
        task.next_run_at = time.time()
        await self.session.flush()
        await self._outbox_enqueue_run(task)
        return task

    async def resume_from_checkpoint(self, task_id: uuid.UUID) -> Task | None:
        task = await self.get(task_id)
        if not task:
            return None
        if task.status in TERMINAL:
            return None
        cp = dict(task.checkpoint or {})
        if cp.get("resume_safe") is False and cp.get("side_effect_pending"):
            # Non-idempotent mid-flight: operator must ack or reset cursor
            raise ValueError("resume_blocked_pending_side_effect")
        cp["resumed"] = True
        task.checkpoint = cp
        task.status = TaskStatus.QUEUED.value
        task.queued_at = time.time()
        await self.session.flush()
        await self._outbox_enqueue_run(task)
        return task

    async def request_cancel(
        self,
        task_id: uuid.UUID,
        *,
        mode: str = "best_effort",
        reason: str = "cancelled_by_user",
    ) -> Task | None:
        """Cancel immediately if not running; else set cancel_requested for worker propagation."""
        task = await self.get(task_id)
        if not task:
            return None
        if task.status in TERMINAL:
            return None
        if task.status != TaskStatus.RUNNING.value:
            assert_transition(task.status, TaskStatus.CANCELLED.value)
            task.status = TaskStatus.CANCELLED.value
            task.cancel_requested = True
            task.cancel_mode = mode
            task.result = {"ok": False, "error": "cancelled", "reason": reason, "cancel_mode": mode}
            task.lease_owner = None
            task.lease_until = None
            await self.session.flush()
            return task
        # Soft cancel while running — preserve state; worker checks flag
        task.cancel_requested = True
        task.cancel_mode = mode if mode in {"hard", "best_effort"} else "best_effort"
        cp = dict(task.checkpoint or {})
        cp["cancel_requested"] = True
        cp["cancel_mode"] = task.cancel_mode
        task.checkpoint = cp
        await self.session.flush()
        return task

    async def _outbox_enqueue_run(self, task: Task) -> None:
        await enqueue_outbox(
            self.session,
            hub_id=self.hub_id,
            aggregate_id=str(task.id),
            event_type="task.enqueue",
            payload={
                "task_id": str(task.id),
                "hub_id": self.hub_id,
                "user_id": str(self.user_id),
            },
        )

    @staticmethod
    async def claim(
        session: AsyncSession,
        *,
        task_id: uuid.UUID,
        hub_id: str,
        user_id: uuid.UUID | None,
        worker_id: str,
        respect_tenant_limits: bool = True,
    ) -> Task | None:
        """Atomic claim: QUEUED/RETRY/PENDING or expired RUNNING lease → RUNNING."""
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
        if task.status == TaskStatus.COMPLETED.value:
            return None
        if task.status == TaskStatus.CANCELLED.value or (
            task.cancel_requested and task.status != TaskStatus.RUNNING.value
        ):
            if task.status != TaskStatus.CANCELLED.value:
                task.status = TaskStatus.CANCELLED.value
                await session.flush()
            return None

        cp = dict(task.checkpoint or {})
        lease_until = float(
            task.lease_until if task.lease_until is not None else (cp.get("lease_until") or 0)
        )
        if task.status == TaskStatus.RUNNING.value and lease_until > now:
            return None
        if task.status not in CLAIMABLE:
            return None
        if task.next_run_at is not None and float(task.next_run_at) > now:
            return None
        if task.deadline_at is not None and float(task.deadline_at) < now:
            task.status = TaskStatus.EXPIRED.value
            task.result = {"ok": False, "error": "deadline_exceeded"}
            await session.flush()
            return None

        if respect_tenant_limits:
            ok, reason = await can_claim_for_tenant(session, hub_id=hub_id)
            if not ok:
                cp["defer_reason"] = reason
                task.checkpoint = cp
                await session.flush()
                return None

        if task.status == TaskStatus.RUNNING.value and lease_until <= now:
            cp["recovered_stale_lease"] = True

        attempts = int(task.attempts or cp.get("attempts") or 0) + 1
        max_a = int(task.max_attempts or MAX_ATTEMPTS)
        if attempts > max_a:
            task.status = TaskStatus.DEAD_LETTER.value
            task.dead_letter_reason = "max_attempts_exceeded"
            task.result = {"ok": False, "error": "max_attempts_exceeded", "attempts": attempts}
            task.attempts = attempts
            cp["attempts"] = attempts
            task.checkpoint = cp
            await session.flush()
            return None

        cp["attempts"] = attempts
        cp["lease_owner"] = worker_id
        cp["lease_until"] = now + LEASE_SEC
        cp["heartbeat_at"] = now
        task.checkpoint = cp
        task.attempts = attempts
        task.lease_owner = worker_id
        task.lease_until = now + LEASE_SEC
        task.status = TaskStatus.RUNNING.value
        await session.flush()
        return task

    @staticmethod
    async def heartbeat(session: AsyncSession, task: Task, *, worker_id: str) -> bool:
        cp = dict(task.checkpoint or {})
        if (task.lease_owner or cp.get("lease_owner")) != worker_id:
            return False
        now = time.time()
        cp["heartbeat_at"] = now
        cp["lease_until"] = now + LEASE_SEC
        task.checkpoint = cp
        task.lease_until = now + LEASE_SEC
        task.lease_owner = worker_id
        await session.flush()
        return True

    @staticmethod
    async def release_lease(session: AsyncSession, task: Task, *, worker_id: str) -> None:
        cp = dict(task.checkpoint or {})
        if (task.lease_owner or cp.get("lease_owner")) != worker_id:
            return
        cp.pop("lease_until", None)
        cp.pop("lease_owner", None)
        task.checkpoint = cp
        task.lease_owner = None
        task.lease_until = None
        await session.flush()

    @staticmethod
    async def _resolve_github_token(
        session: AsyncSession, task: Task, cp: dict[str, Any]
    ) -> str | None:
        """Decrypt connection access_token for draft-PR handler. Never logs the token."""
        try:
            from ai_hub_core.models import IntegrationConnection
            from ai_hub_integrations.secret_box import decrypt_token_blob
        except ImportError:
            return None
        src = cp.get("source") or {}
        cid_raw = src.get("connection_id")
        if not cid_raw:
            return None
        try:
            cid = uuid.UUID(str(cid_raw))
        except ValueError:
            return None
        q = await session.execute(
            select(IntegrationConnection).where(
                IntegrationConnection.id == cid,
                IntegrationConnection.hub_id == task.hub_id,
            )
        )
        row = q.scalar_one_or_none()
        if not row or not row.secret_blob or row.status == "revoked":
            return None
        try:
            blob = decrypt_token_blob(row.secret_blob)
        except Exception:  # noqa: BLE001
            return None
        tok = str(blob.get("access_token") or "").strip()
        return tok or None

    @staticmethod
    async def execute_claimed(session: AsyncSession, task: Task, *, worker_id: str) -> Task:
        """Run registered handler for an already-claimed task. Same path for worker/inline."""
        cp = dict(task.checkpoint or {})
        if (task.lease_owner or cp.get("lease_owner")) != worker_id:
            raise PermissionError("lease_mismatch")

        # Propagate cancel — provider cancel is best-effort
        if task.cancel_requested or cp.get("cancel_requested"):
            mode = task.cancel_mode or cp.get("cancel_mode") or "best_effort"
            task.status = TaskStatus.CANCELLED.value
            task.result = {
                "ok": False,
                "error": "cancelled",
                "cancel_mode": mode,
                "cancel_propagation": "best_effort",
            }
            await TaskService.release_lease(session, task, worker_id=worker_id)
            await session.flush()
            return task

        if task.deadline_at is not None and float(task.deadline_at) < time.time():
            task.status = TaskStatus.EXPIRED.value
            task.result = {"ok": False, "error": "deadline_exceeded"}
            await TaskService.release_lease(session, task, worker_id=worker_id)
            await session.flush()
            return task

        handler = cp.get("handler")
        payload = dict(cp.get("payload") or {})
        payload.setdefault("title", task.title)
        # Expose cancel flag + attempt to handlers that can check mid-flight
        payload["_cancel_requested"] = bool(task.cancel_requested)
        payload["attempt_hint"] = int(task.attempts or cp.get("attempts") or 0)
        # Inject GitHub token from encrypted connection (never persist token into checkpoint)
        if (
            isinstance(handler, str)
            and handler == "github_issue_draft_pr"
            and not payload.get("access_token")
        ):
            token = await TaskService._resolve_github_token(session, task, cp)
            if token:
                payload["access_token"] = token
        try:
            result = await run_handler(handler if isinstance(handler, str) else None, payload)
        except Exception as exc:  # noqa: BLE001
            result = {
                "ok": False,
                "error": f"handler_exception:{type(exc).__name__}",
                "detail": str(exc),
                "retryable": True,
            }

        # Re-check cancel after work (best-effort if provider ignored cancel)
        if task.cancel_requested:
            result = {
                **result,
                "cancel_mode": task.cancel_mode or "best_effort",
                "cancel_propagation": "best_effort",
                "note": "cancel_observed_after_handler",
            }
            if not result.get("ok"):
                task.status = TaskStatus.CANCELLED.value
                task.result = {**result, "error": result.get("error") or "cancelled"}
                cp["step"] = int(cp.get("step") or 0) + 1
                task.checkpoint = cp
                await TaskService.release_lease(session, task, worker_id=worker_id)
                await session.flush()
                return task

        cp["step"] = int(cp.get("step") or 0) + 1
        cp["worker"] = worker_id
        classified = classify_result(result)
        attempts = int(task.attempts or cp.get("attempts") or 0)
        max_a = int(task.max_attempts or MAX_ATTEMPTS)

        if result.get("ok"):
            task.status = TaskStatus.COMPLETED.value
            task.result = result
            await TaskService.release_lease(session, task, worker_id=worker_id)
        elif classified.retryable and attempts < max_a:
            delay_at = next_run_at(time.time(), attempts)
            task.status = TaskStatus.RETRY.value
            task.next_run_at = delay_at
            task.queued_at = time.time()
            task.result = {**result, "retryable": True, "error": classified.code}
            cp["next_run_at"] = delay_at
            await TaskService.release_lease(session, task, worker_id=worker_id)
            await enqueue_outbox(
                session,
                hub_id=task.hub_id,
                aggregate_id=str(task.id),
                event_type="task.enqueue",
                payload={
                    "task_id": str(task.id),
                    "hub_id": task.hub_id,
                    "user_id": str(task.user_id),
                    "delayed_until": delay_at,
                },
            )
        elif attempts >= max_a:
            task.status = TaskStatus.DEAD_LETTER.value
            task.dead_letter_reason = classified.code
            task.result = {**result, "retryable": False, "error": classified.code}
            await TaskService.release_lease(session, task, worker_id=worker_id)
        else:
            task.status = TaskStatus.FAILED.value
            task.result = {**result, "retryable": False, "error": classified.code}
            await TaskService.release_lease(session, task, worker_id=worker_id)

        task.checkpoint = cp
        _sync_lease_columns(task, cp)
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
            respect_tenant_limits=False,
        )
        if not task:
            return None
        return await self.execute_claimed(self.session, task, worker_id=worker_id)


async def enqueue_task_job(
    *,
    task_id: str,
    hub_id: str,
    user_id: str,
    trace_ctx: dict | None = None,
) -> dict:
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
    # Propagate safe trace baggage (no prompts/secrets)
    baggage = dict(trace_ctx or {})
    try:
        from ai_hub_core.observability.context import current_context, inject_mapping

        if not baggage:
            inject_mapping(baggage)
        else:
            ctx = current_context()
            if ctx and "trace_id" not in baggage:
                inject_mapping(baggage, ctx)
        baggage.setdefault("job_id", task_id)
        baggage.setdefault("tenant_id", hub_id)
        baggage.setdefault("actor_type", "system")
    except Exception:  # noqa: BLE001
        baggage.setdefault("job_id", task_id)
        baggage.setdefault("tenant_id", hub_id)
    try:
        settings = RedisSettings.from_dsn(redis_url)
        settings.conn_timeout = 0.5
        pool = await create_pool(settings, retry=0)
        job = await pool.enqueue_job("run_task", task_id, hub_id, user_id, baggage)
        await pool.aclose()
        return {"ok": True, "job_id": job.job_id if job else None, "trace_id": baggage.get("trace_id")}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "code": "broker_unavailable"}


def allow_inline_execution() -> bool:
    """Inline path only for tests/dev — never implied production success."""
    return os.getenv("AIHUB_ALLOW_INLINE_TASKS", "").strip() in {"1", "true", "yes"}
