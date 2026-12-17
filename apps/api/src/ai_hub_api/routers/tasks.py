from __future__ import annotations

import uuid

from ai_hub_core.audit import write_audit
from ai_hub_tasks.service import TaskService, TaskStatus
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db
from ai_hub_api.schemas import (
    TaskCreate,
)

router = APIRouter(tags=['tasks'])

@router.post("/api/v1/tasks")
async def create_task(
    body: TaskCreate,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    task = await svc.create(
        body.title,
        agent_id=body.agent_id,
        conversation_id=body.conversation_id,
        needs_confirmation=body.needs_confirmation,
    )
    if body.needs_confirmation:
        await svc.set_status(task.id, TaskStatus.WAITING_CONFIRMATION)
    await session.commit()
    return {"id": str(task.id), "status": task.status, "title": task.title}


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
    await write_audit(session, hub_id=ctx.hub_id, user_id=ctx.user.id, action="task.confirm", resource=str(task_id))
    await session.commit()
    return {"id": str(task.id), "status": task.status}


@router.post("/api/v1/tasks/{task_id}/resume")
async def resume_task(
    task_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    task = await svc.resume_from_checkpoint(task_id)
    if not task:
        raise HTTPException(404, "Task not found")
    # Worker ARQ run_task is not implemented — do not fake completion.
    raise HTTPException(
        status_code=501,
        detail={
            "error": "worker_run_task_not_implemented",
            "task_id": str(task.id),
            "status": task.status,
            "checkpoint": task.checkpoint,
            "message": "Task worker execution is not implemented yet; resume is a no-op.",
        },
    )


@router.get("/api/v1/tasks")
async def list_tasks(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    return [
        {"id": str(t.id), "title": t.title, "status": t.status, "checkpoint": t.checkpoint, "result": t.result}
        for t in await svc.list()
    ]


