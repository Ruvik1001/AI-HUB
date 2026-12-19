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
from ai_hub_tasks.envelope import (
    JOB_SCHEMA_VERSION,
    bound_payload,
    new_correlation_id,
    payload_ref_for,
)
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
    if "fencing_token" in cp:
        task.fencing_token = int(cp["fencing_token"] or 0)
    if cp.get("correlation_id") and not getattr(task, "correlation_id", None):
        task.correlation_id = str(cp["correlation_id"])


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
        project_id: uuid.UUID | None = None,
        kind: str | None = None,
        correlation_id: str | None = None,
        requested_capabilities: list[str] | None = None,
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
        safe_payload = bound_payload(payload or {"message": title})
        # Keep operational payload (may include non-secret fields); strip secrets for ref
        op_payload = dict(payload or {"message": title})
        for sk in ("access_token", "token", "password", "secret", "authorization", "api_key"):
            op_payload.pop(sk, None)
        corr = correlation_id or new_correlation_id()
        job_kind = (kind or handler or "task").strip()[:64]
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
            project_id=project_id,
            kind=job_kind,
            schema_version=JOB_SCHEMA_VERSION,
            correlation_id=corr,
            fencing_token=0,
            checkpoint={
                "step": 0,
                "attempts": 0,
                "handler": handler,
                "kind": job_kind,
                "schema_version": JOB_SCHEMA_VERSION,
                "payload": op_payload,
                "payload_ref": payload_ref_for(safe_payload),
                "idempotency_key": key,
                "correlation_id": corr,
                "project_id": str(project_id) if project_id else None,
                "requested_capabilities": list(requested_capabilities or []),
                "fencing_token": 0,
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
        """Approve waiting_confirmation or waiting_approval → queued (durable checkpoint)."""
        task = await self.get(task_id)
        if not task:
            return None
        if task.status not in {
            TaskStatus.WAITING_CONFIRMATION.value,
            TaskStatus.WAITING_APPROVAL.value,
        }:
            return None
        assert_transition(task.status, TaskStatus.QUEUED.value)
        task.status = TaskStatus.QUEUED.value
        task.needs_confirmation = False
        task.queued_at = time.time()
        task.next_run_at = time.time()
        cp = dict(task.checkpoint or {})
        cp["approved_at"] = time.time()
        cp["resume_safe"] = True
        # After approval, handler may proceed without replaying prior side effects
        if cp.get("approval"):
            cp["approval"] = {**dict(cp["approval"]), "resolved": True}
        # Mark payload approved for gates that check it
        payload = dict(cp.get("payload") or {})
        payload["approved"] = True
        cp["payload"] = payload
        task.checkpoint = cp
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
        if task.status in {
            TaskStatus.WAITING_APPROVAL.value,
            TaskStatus.WAITING_CONFIRMATION.value,
        }:
            raise ValueError("approval_required")
        cp = dict(task.checkpoint or {})
        if cp.get("resume_safe") is False and cp.get("side_effect_pending"):
            # Non-idempotent mid-flight: operator must ack or reset cursor
            raise ValueError("resume_blocked_pending_side_effect")
        assert_transition(task.status, TaskStatus.QUEUED.value)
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
            assert_transition(task.status, TaskStatus.DEAD_LETTER.value)
            task.status = TaskStatus.DEAD_LETTER.value
            task.dead_letter_reason = "max_attempts_exceeded"
            task.result = {"ok": False, "error": "max_attempts_exceeded", "attempts": attempts}
            task.attempts = attempts
            cp["attempts"] = attempts
            task.checkpoint = cp
            await session.flush()
            return None

        # Fencing token: increments on every successful claim so a stale worker
        # holding an old token cannot complete after reclaim.
        fence = int(getattr(task, "fencing_token", 0) or cp.get("fencing_token") or 0) + 1
        assert_transition(task.status, TaskStatus.RUNNING.value)
        cp["attempts"] = attempts
        cp["lease_owner"] = worker_id
        cp["lease_until"] = now + LEASE_SEC
        cp["heartbeat_at"] = now
        cp["fencing_token"] = fence
        task.checkpoint = cp
        task.attempts = attempts
        task.lease_owner = worker_id
        task.lease_until = now + LEASE_SEC
        task.fencing_token = fence
        task.status = TaskStatus.RUNNING.value
        await session.flush()
        return task

    @staticmethod
    async def heartbeat(
        session: AsyncSession,
        task: Task,
        *,
        worker_id: str,
        fencing_token: int | None = None,
    ) -> bool:
        cp = dict(task.checkpoint or {})
        if (task.lease_owner or cp.get("lease_owner")) != worker_id:
            return False
        current_fence = int(getattr(task, "fencing_token", 0) or cp.get("fencing_token") or 0)
        if fencing_token is not None and int(fencing_token) != current_fence:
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
    async def release_lease(
        session: AsyncSession,
        task: Task,
        *,
        worker_id: str,
        fencing_token: int | None = None,
    ) -> None:
        cp = dict(task.checkpoint or {})
        if (task.lease_owner or cp.get("lease_owner")) != worker_id:
            return
        current_fence = int(getattr(task, "fencing_token", 0) or cp.get("fencing_token") or 0)
        if fencing_token is not None and int(fencing_token) != current_fence:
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
            from ai_hub_core.secret_box import decrypt_token_blob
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
    async def execute_claimed(
        session: AsyncSession,
        task: Task,
        *,
        worker_id: str,
        fencing_token: int | None = None,
    ) -> Task:
        """Run registered handler for an already-claimed task. Same path for worker/inline."""
        cp = dict(task.checkpoint or {})
        if (task.lease_owner or cp.get("lease_owner")) != worker_id:
            raise PermissionError("lease_mismatch")
        current_fence = int(getattr(task, "fencing_token", 0) or cp.get("fencing_token") or 0)
        if fencing_token is not None and int(fencing_token) != current_fence:
            raise PermissionError("fencing_token_mismatch")
        # Default: bind to current fence so mid-flight reclaim cannot complete
        fence = current_fence

        # Propagate cancel — provider cancel is best-effort
        if task.cancel_requested or cp.get("cancel_requested"):
            mode = task.cancel_mode or cp.get("cancel_mode") or "best_effort"
            assert_transition(task.status, TaskStatus.CANCELLED.value)
            task.status = TaskStatus.CANCELLED.value
            task.result = {
                "ok": False,
                "error": "cancelled",
                "cancel_mode": mode,
                "cancel_propagation": "best_effort",
            }
            await TaskService.release_lease(
                session, task, worker_id=worker_id, fencing_token=fence
            )
            await session.flush()
            return task

        if task.deadline_at is not None and float(task.deadline_at) < time.time():
            assert_transition(task.status, TaskStatus.EXPIRED.value)
            task.status = TaskStatus.EXPIRED.value
            task.result = {"ok": False, "error": "deadline_exceeded"}
            await TaskService.release_lease(
                session, task, worker_id=worker_id, fencing_token=fence
            )
            await session.flush()
            return task

        # Stale worker detection before side effects
        if (task.lease_owner or cp.get("lease_owner")) != worker_id:
            raise PermissionError("lease_mismatch")
        if int(getattr(task, "fencing_token", 0) or 0) != fence:
            raise PermissionError("fencing_token_mismatch")

        handler = cp.get("handler")
        payload = dict(cp.get("payload") or {})
        payload.setdefault("title", task.title)
        payload["task_id"] = str(task.id)
        # Propagate acceptance criteria from durable checkpoint (never tokens)
        if cp.get("acceptance_criteria") and "acceptance_criteria" not in payload:
            payload["acceptance_criteria"] = list(cp.get("acceptance_criteria") or [])
        # Expose cancel flag + attempt to handlers that can check mid-flight
        payload["_cancel_requested"] = bool(task.cancel_requested)
        payload["attempt_hint"] = int(task.attempts or cp.get("attempts") or 0)
        payload["_fencing_token"] = fence
        # Inject GitHub token from encrypted connection (never persist token into checkpoint)
        if (
            isinstance(handler, str)
            and handler == "github_issue_draft_pr"
            and not payload.get("access_token")
        ):
            token = await TaskService._resolve_github_token(session, task, cp)
            if token:
                payload["access_token"] = token
        # Inbox: skip re-execution when the same hub+idempotency side effect already acked.
        from ai_hub_tasks.inbox import ack_side_effect, begin_side_effect

        effect_key = None
        if task.idempotency_key:
            effect_key = f"task:{task.hub_id}:{task.idempotency_key}:{handler or 'unknown'}"
            prior = await begin_side_effect(session, hub_id=task.hub_id, effect_key=effect_key)
            if prior is not None:
                result = dict(prior)
                result.setdefault("inbox_replay", True)
            else:
                prior = None
        else:
            prior = None

        if prior is None:
            try:
                result = await run_handler(handler if isinstance(handler, str) else None, payload)
            except Exception as exc:  # noqa: BLE001
                result = {
                    "ok": False,
                    "error": f"handler_exception:{type(exc).__name__}",
                    "detail": str(exc),
                    "retryable": True,
                }
            if effect_key and result.get("ok"):
                await ack_side_effect(
                    session,
                    hub_id=task.hub_id,
                    effect_key=effect_key,
                    result=dict(result),
                    payload={"handler": handler},
                )

        # Re-read fencing — stale worker must not commit success after reclaim
        await session.refresh(task)
        if int(getattr(task, "fencing_token", 0) or 0) != fence:
            raise PermissionError("fencing_token_mismatch")
        if (task.lease_owner or "") != worker_id:
            raise PermissionError("lease_mismatch")

        # Re-check cancel after work (best-effort if provider ignored cancel)
        if task.cancel_requested:
            result = {
                **result,
                "cancel_mode": task.cancel_mode or "best_effort",
                "cancel_propagation": "best_effort",
                "note": "cancel_observed_after_handler",
            }
            if not result.get("ok"):
                assert_transition(task.status, TaskStatus.CANCELLED.value)
                task.status = TaskStatus.CANCELLED.value
                task.result = {**result, "error": result.get("error") or "cancelled"}
                cp["step"] = int(cp.get("step") or 0) + 1
                task.checkpoint = cp
                await TaskService.release_lease(
                    session, task, worker_id=worker_id, fencing_token=fence
                )
                await session.flush()
                return task

        cp["step"] = int(cp.get("step") or 0) + 1
        cp["worker"] = worker_id
        classified = classify_result(result)
        attempts = int(task.attempts or cp.get("attempts") or 0)
        max_a = int(task.max_attempts or MAX_ATTEMPTS)

        if result.get("needs_approval") and not result.get("ok"):
            # Durable approval checkpoint — release lease; never complete side effects yet
            assert_transition(task.status, TaskStatus.WAITING_APPROVAL.value)
            task.status = TaskStatus.WAITING_APPROVAL.value
            task.needs_confirmation = True
            task.result = {
                **result,
                "ok": False,
                "waiting_approval": True,
                "error": result.get("approval_reason") or "needs_approval",
            }
            cp["approval"] = {
                "reason": result.get("approval_reason") or "needs_approval",
                "at": time.time(),
                "resolved": False,
            }
            cp["resume_safe"] = True
            cp["side_effect_pending"] = False
            await TaskService.release_lease(
                session, task, worker_id=worker_id, fencing_token=fence
            )
        elif result.get("ok"):
            assert_transition(task.status, TaskStatus.COMPLETED.value)
            task.status = TaskStatus.COMPLETED.value
            task.result = result
            await TaskService.release_lease(
                session, task, worker_id=worker_id, fencing_token=fence
            )
        elif classified.retryable and attempts < max_a:
            delay_at = next_run_at(time.time(), attempts)
            # Delayed retry → scheduled; immediate → retry
            next_status = (
                TaskStatus.SCHEDULED.value
                if delay_at > time.time() + 0.5
                else TaskStatus.RETRY.value
            )
            assert_transition(task.status, next_status)
            task.status = next_status
            task.next_run_at = delay_at
            task.queued_at = time.time()
            task.result = {**result, "retryable": True, "error": classified.code}
            cp["next_run_at"] = delay_at
            await TaskService.release_lease(
                session, task, worker_id=worker_id, fencing_token=fence
            )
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
            assert_transition(task.status, TaskStatus.DEAD_LETTER.value)
            task.status = TaskStatus.DEAD_LETTER.value
            task.dead_letter_reason = classified.code
            task.result = {**result, "retryable": False, "error": classified.code}
            await TaskService.release_lease(
                session, task, worker_id=worker_id, fencing_token=fence
            )
        else:
            assert_transition(task.status, TaskStatus.FAILED.value)
            task.status = TaskStatus.FAILED.value
            task.result = {**result, "retryable": False, "error": classified.code}
            await TaskService.release_lease(
                session, task, worker_id=worker_id, fencing_token=fence
            )

        task.checkpoint = cp
        _sync_lease_columns(task, cp)
        await session.flush()
        return task

    async def replay_dead_letter(self, task_id: uuid.UUID) -> Task | None:
        """Operator replay: dead_letter → queued with outbox enqueue (idempotent handlers)."""
        task = await self.get(task_id)
        if not task or task.status != TaskStatus.DEAD_LETTER.value:
            return None
        assert_transition(task.status, TaskStatus.QUEUED.value)
        task.status = TaskStatus.QUEUED.value
        task.dead_letter_reason = None
        task.cancel_requested = False
        task.queued_at = time.time()
        task.next_run_at = None
        cp = dict(task.checkpoint or {})
        cp["replayed_at"] = time.time()
        task.checkpoint = cp
        await self.session.flush()
        await self._outbox_enqueue_run(task)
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
        fence = int(getattr(task, "fencing_token", 0) or 0)
        return await self.execute_claimed(
            self.session, task, worker_id=worker_id, fencing_token=fence
        )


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
