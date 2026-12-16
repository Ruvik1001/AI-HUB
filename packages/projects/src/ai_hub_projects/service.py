from __future__ import annotations

import uuid

from ai_hub_core.models import Project
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


class ProjectService:
    def __init__(self, session: AsyncSession, hub_id: str, user_id: uuid.UUID):
        self.session = session
        self.hub_id = hub_id
        self.user_id = user_id

    async def create_remote(self, name: str, git_url: str) -> Project:
        p = Project(
            hub_id=self.hub_id,
            owner_user_id=self.user_id,
            name=name,
            mode="remote",
            git_url=git_url,
            meta={"indexed": False, "index_note": "clone+index on worker"},
        )
        self.session.add(p)
        await self.session.flush()
        return p

    async def create_local(self, name: str, local_alias: str, upload_mode: str = "snippets") -> Project:
        p = Project(
            hub_id=self.hub_id,
            owner_user_id=self.user_id,
            name=name,
            mode="local",
            local_alias=local_alias,
            upload_mode=upload_mode,
            meta={"tree_uploaded": False},
        )
        self.session.add(p)
        await self.session.flush()
        return p

    async def mark_indexed(self, project_id: uuid.UUID) -> Project | None:
        p = await self.get(project_id)
        if not p or p.mode != "remote":
            return None
        meta = dict(p.meta or {})
        meta["indexed"] = True
        p.meta = meta
        await self.session.flush()
        return p

    async def get(self, project_id: uuid.UUID) -> Project | None:
        result = await self.session.execute(
            select(Project).where(
                Project.id == project_id,
                Project.hub_id == self.hub_id,
                Project.owner_user_id == self.user_id,
            )
        )
        return result.scalar_one_or_none()

    async def list(self) -> list[Project]:
        result = await self.session.execute(
            select(Project).where(Project.hub_id == self.hub_id, Project.owner_user_id == self.user_id)
        )
        return list(result.scalars().all())
