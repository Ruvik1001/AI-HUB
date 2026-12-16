from __future__ import annotations

import uuid
from enum import Enum

from ai_hub_core.models import Task
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    WAITING_CONFIRMATION = "waiting_confirmation"
    COMPLETED = "completed"
    FAILED = "failed"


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
    ) -> Task:
        task = Task(
            hub_id=self.hub_id,
            user_id=self.user_id,
            title=title,
            agent_id=agent_id,
            conversation_id=conversation_id,
            status=TaskStatus.PENDING.value,
            needs_confirmation=needs_confirmation,
            checkpoint={"step": 0},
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
        task.status = TaskStatus.RUNNING.value
        task.needs_confirmation = False
        await self.session.flush()
        return task

    async def resume_from_checkpoint(self, task_id: uuid.UUID) -> Task | None:
        task = await self.get(task_id)
        if not task:
            return None
        cp = dict(task.checkpoint or {})
        cp["resumed"] = True
        cp["step"] = int(cp.get("step") or 0) + 1
        task.checkpoint = cp
        task.status = TaskStatus.RUNNING.value
        await self.session.flush()
        return task
