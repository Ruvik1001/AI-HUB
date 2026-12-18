from __future__ import annotations

import uuid

from ai_hub_core.audit import write_audit
from ai_hub_core.models import Role
from ai_hub_tasks.envelope import diagnostics_for_task, envelope_from_task, redact_payload
from ai_hub_tasks.metrics import collect_job_metrics
from ai_hub_tasks.reconciliation import scan_anomalies
from ai_hub_tasks.service import (
    TaskService,
    TaskStatus,
    allow_inline_execution,
    enqueue_task_job,
)
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db
from ai_hub_api.schemas import TaskCreate

router = APIRouter(tags=["tasks"])


@router.get("/api/v1/tasks/ops/reconciliation")
async def tasks_reconciliation(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Operator view of stuck / expired-lease / dead-letter jobs."""
    if ctx.user.role not in {Role.OWNER, Role.ADMIN}:
        raise HTTPException(403, "owner_or_admin_required")
    anomalies = await scan_anomalies(session)
    metrics = await collect_job_metrics(session)
    return {"hub_id": ctx.hub_id, "anomalies": anomalies, "metrics": metrics}


@router.post("/api/v1/tasks")
async def create_task(
    body: TaskCreate,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    handler = getattr(body, "handler", None) or "echo"
    payload = getattr(body, "payload", None)
    try:
        task = await svc.create(
            body.title,
            agent_id=body.agent_id,
            conversation_id=body.conversation_id,
            needs_confirmation=body.needs_confirmation,
            handler=handler,
            payload=payload,
            idempotency_key=getattr(body, "idempotency_key", None),
            project_id=getattr(body, "project_id", None),
            kind=getattr(body, "kind", None),
            correlation_id=getattr(body, "correlation_id", None),
            requested_capabilities=getattr(body, "requested_capabilities", None),
            max_attempts=getattr(body, "max_attempts", None),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    enq: dict = {"ok": False, "error": "not_queued"}
    if not body.needs_confirmation:
        await svc.queue(task.id)
        await session.commit()
        enq = await enqueue_task_job(
            task_id=str(task.id), hub_id=ctx.hub_id, user_id=str(ctx.user.id)
        )
        if not enq.get("ok"):
            # Leave QUEUED — do not fake complete. Client can POST /resume or /run.
            await session.refresh(task)
            return {
                "id": str(task.id),
                "status": task.status,
                "title": task.title,
                "handler": (task.checkpoint or {}).get("handler"),
                "enqueue": enq,
                "queued": True,
                "message": "Task queued in DB; worker enqueue unavailable — call /resume when Redis is up",
            }
    await session.commit()
    return {
        "id": str(task.id),
        "status": task.status,
        "title": task.title,
        "handler": (task.checkpoint or {}).get("handler"),
        "enqueue": enq,
    }


@router.post("/api/v1/tasks/{task_id}/confirm")
async def confirm_task(
    task_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    task = await svc.confirm(task_id)
    if not task:
        raise HTTPException(400, "Cannot confirm")
    await write_audit(
        session, hub_id=ctx.hub_id, user_id=ctx.user.id, action="task.confirm", resource=str(task_id)
    )
    await session.commit()
    enq = await enqueue_task_job(
        task_id=str(task.id), hub_id=ctx.hub_id, user_id=str(ctx.user.id)
    )
    return {"id": str(task.id), "status": task.status, "enqueue": enq, "queued": True}


@router.post("/api/v1/tasks/{task_id}/resume")
async def resume_task(
    task_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    try:
        task = await svc.resume_from_checkpoint(task_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not task:
        raise HTTPException(404, "Task not found or not resumable")
    await session.commit()
    enq = await enqueue_task_job(
        task_id=str(task.id), hub_id=ctx.hub_id, user_id=str(ctx.user.id)
    )
    if enq.get("ok"):
        return {
            "id": str(task.id),
            "status": task.status,
            "checkpoint": task.checkpoint,
            "enqueue": enq,
            "accepted": True,
        }
    if allow_inline_execution():
        task = await svc.run_inline(task.id)
        await session.commit()
        assert task
        return {
            "id": str(task.id),
            "status": task.status,
            "checkpoint": task.checkpoint,
            "result": task.result,
            "enqueue": enq,
            "inline": True,
        }
    # Honest: queued in DB, not executed
    raise HTTPException(
        status_code=503,
        detail={
            "error": "worker_enqueue_unavailable",
            "task_id": str(task.id),
            "status": task.status,
            "enqueue": enq,
            "message": "Task remains queued; start worker/Redis or set AIHUB_ALLOW_INLINE_TASKS=1 for dev",
        },
    )


@router.post("/api/v1/tasks/{task_id}/run")
async def run_task_now(
    task_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Explicit run: enqueue, or inline only when AIHUB_ALLOW_INLINE_TASKS=1."""
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    task = await svc.queue(task_id)
    if not task:
        raise HTTPException(404, "Task not found or not runnable")
    await session.commit()
    enq = await enqueue_task_job(
        task_id=str(task.id), hub_id=ctx.hub_id, user_id=str(ctx.user.id)
    )
    if enq.get("ok"):
        return {"id": str(task.id), "status": task.status, "enqueue": enq, "accepted": True}
    if allow_inline_execution():
        task = await svc.run_inline(task.id)
        await session.commit()
        assert task
        return {
            "id": str(task.id),
            "status": task.status,
            "result": task.result,
            "inline": True,
            "enqueue": enq,
        }
    raise HTTPException(503, detail={"error": "worker_enqueue_unavailable", "enqueue": enq})


def _task_public(t) -> dict:
    cp = dict(t.checkpoint or {})
    # Never leak secrets from checkpoint payload in API
    if isinstance(cp.get("payload"), dict):
        cp = {**cp, "payload": redact_payload(cp["payload"])}
    env = envelope_from_task(t)
    diag = diagnostics_for_task(t)
    return {
        "id": str(t.id),
        "title": t.title,
        "status": t.status,
        "public_state": diag["public_state"],
        "agent_id": t.agent_id,
        "conversation_id": str(t.conversation_id) if t.conversation_id else None,
        "needs_confirmation": t.needs_confirmation,
        "handler": cp.get("handler"),
        "kind": getattr(t, "kind", None) or cp.get("kind"),
        "schema_version": getattr(t, "schema_version", None) or cp.get("schema_version"),
        "correlation_id": getattr(t, "correlation_id", None) or cp.get("correlation_id"),
        "project_id": str(t.project_id) if getattr(t, "project_id", None) else cp.get("project_id"),
        "attempts": getattr(t, "attempts", None) or cp.get("attempts"),
        "fencing_token": getattr(t, "fencing_token", None) or cp.get("fencing_token"),
        "lease_until": getattr(t, "lease_until", None) or cp.get("lease_until"),
        "lease_owner": getattr(t, "lease_owner", None) or cp.get("lease_owner"),
        "next_run_at": getattr(t, "next_run_at", None),
        "cancel_requested": bool(getattr(t, "cancel_requested", False)),
        "cancel_mode": getattr(t, "cancel_mode", None),
        "dead_letter_reason": getattr(t, "dead_letter_reason", None),
        "idempotency_key": getattr(t, "idempotency_key", None) or cp.get("idempotency_key"),
        "envelope": env.to_dict(),
        "diagnostics": diag,
        "checkpoint": cp,
        "result": redact_payload(t.result) if isinstance(t.result, dict) else t.result,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }


@router.get("/api/v1/tasks")
async def list_tasks(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    return [_task_public(t) for t in await svc.list()]


@router.get("/api/v1/tasks/{task_id}")
async def get_task(
    task_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    task = await svc.get(task_id)
    if not task:
        raise HTTPException(404, "Task not found")
    return _task_public(task)


@router.post("/api/v1/tasks/{task_id}/replay")
async def replay_dead_letter_task(
    task_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Safe operator replay from dead_letter → queued (handlers must be idempotent)."""
    if ctx.user.role not in {Role.OWNER, Role.ADMIN}:
        raise HTTPException(403, "owner_or_admin_required")
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    task = await svc.replay_dead_letter(task_id)
    if not task:
        existing = await svc.get(task_id)
        if not existing:
            raise HTTPException(404, "Task not found")
        raise HTTPException(400, f"Cannot replay status={existing.status}")
    await write_audit(
        session,
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        action="task.replay",
        resource=str(task_id),
    )
    await session.commit()
    enq = await enqueue_task_job(
        task_id=str(task.id), hub_id=ctx.hub_id, user_id=str(ctx.user.id)
    )
    body = _task_public(task)
    body["enqueue"] = enq
    body["message"] = "Requeued from dead_letter; ensure handler side effects are idempotent"
    return body


@router.post("/api/v1/tasks/{task_id}/cancel")
async def cancel_task(
    task_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    task = await svc.request_cancel(task_id, mode="best_effort", reason="cancelled_by_user")
    if not task:
        existing = await svc.get(task_id)
        if not existing:
            raise HTTPException(404, "Task not found")
        raise HTTPException(400, f"Cannot cancel status={existing.status}")
    await write_audit(
        session, hub_id=ctx.hub_id, user_id=ctx.user.id, action="task.cancel", resource=str(task_id)
    )
    await session.commit()
    await session.refresh(task)
    body = _task_public(task)
    body["cancel_requested"] = bool(task.cancel_requested)
    body["cancel_mode"] = task.cancel_mode
    if task.status == TaskStatus.RUNNING.value and task.cancel_requested:
        body["cancel_propagation"] = "best_effort"
        body["message"] = "Cancel requested; worker will stop or mark best_effort after current step"
    return body
