from __future__ import annotations

import uuid

from ai_hub_core.audit import write_audit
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
    task = await svc.resume_from_checkpoint(task_id)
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
    cp = t.checkpoint or {}
    return {
        "id": str(t.id),
        "title": t.title,
        "status": t.status,
        "agent_id": t.agent_id,
        "conversation_id": str(t.conversation_id) if t.conversation_id else None,
        "needs_confirmation": t.needs_confirmation,
        "handler": cp.get("handler"),
        "attempts": cp.get("attempts"),
        "lease_until": cp.get("lease_until"),
        "checkpoint": t.checkpoint,
        "result": t.result,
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


@router.post("/api/v1/tasks/{task_id}/cancel")
async def cancel_task(
    task_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    task = await svc.get(task_id)
    if not task:
        raise HTTPException(404, "Task not found")
    if task.status in {
        TaskStatus.COMPLETED.value,
        TaskStatus.CANCELLED.value,
        TaskStatus.EXPIRED.value,
    }:
        raise HTTPException(400, f"Cannot cancel status={task.status}")
    task = await svc.set_status(task_id, TaskStatus.CANCELLED, result={"ok": False, "error": "cancelled_by_user"})
    await write_audit(
        session, hub_id=ctx.hub_id, user_id=ctx.user.id, action="task.cancel", resource=str(task_id)
    )
    await session.commit()
    assert task
    await session.refresh(task)
    return _task_public(task)
