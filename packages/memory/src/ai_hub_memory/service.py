from __future__ import annotations

import uuid
from dataclasses import dataclass, field

import yaml
from ai_hub_core.models import MemoryItem
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class WorkingProfile:
    communication_style: str = ""
    code_preferences: str = ""
    review_preferences: str = ""
    forbidden: list[str] = field(default_factory=list)
    favorite_stack: list[str] = field(default_factory=list)
    tasking_style: str = ""
    confirmation_style: str = ""
    default_session_mode: str = "ask"
    notes: str = ""

    def to_prompt_block(self) -> str:
        lines = ["# Working Profile"]
        if self.communication_style:
            lines.append(f"- Style: {self.communication_style}")
        if self.code_preferences:
            lines.append(f"- Code: {self.code_preferences}")
        if self.review_preferences:
            lines.append(f"- Review: {self.review_preferences}")
        if self.forbidden:
            lines.append(f"- Do not: {', '.join(self.forbidden)}")
        if self.favorite_stack:
            lines.append(f"- Stack: {', '.join(self.favorite_stack)}")
        if self.tasking_style:
            lines.append(f"- Tasking: {self.tasking_style}")
        if self.confirmation_style:
            lines.append(f"- Confirm: {self.confirmation_style}")
        if self.notes:
            lines.append(f"- Notes: {self.notes}")
        return "\n".join(lines) if len(lines) > 1 else ""

    def to_yaml(self) -> str:
        return yaml.safe_dump(self.__dict__, sort_keys=False, allow_unicode=True)

    @classmethod
    def from_yaml(cls, text: str) -> WorkingProfile:
        data = yaml.safe_load(text) or {}
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


class MemoryService:
    PROFILE_KEY = "working_profile"

    def __init__(self, session: AsyncSession, hub_id: str, user_id: uuid.UUID):
        self.session = session
        self.hub_id = hub_id
        self.user_id = user_id

    async def upsert(
        self,
        *,
        scope: str,
        content: str,
        key: str = "",
        project_id: uuid.UUID | None = None,
        meta: dict | None = None,
    ) -> MemoryItem:
        if key:
            existing = await self._find_by_key(scope, key, project_id)
            if existing:
                existing.content = content
                existing.meta = meta or existing.meta
                existing.deleted = False
                await self.session.flush()
                return existing
        item = MemoryItem(
            hub_id=self.hub_id,
            user_id=self.user_id,
            scope=scope,
            project_id=project_id,
            key=key,
            content=content,
            meta=meta or {},
        )
        self.session.add(item)
        await self.session.flush()
        return item

    async def _find_by_key(
        self, scope: str, key: str, project_id: uuid.UUID | None
    ) -> MemoryItem | None:
        q = select(MemoryItem).where(
            MemoryItem.hub_id == self.hub_id,
            MemoryItem.user_id == self.user_id,
            MemoryItem.scope == scope,
            MemoryItem.key == key,
            MemoryItem.deleted.is_(False),
        )
        if project_id:
            q = q.where(MemoryItem.project_id == project_id)
        result = await self.session.execute(q)
        return result.scalar_one_or_none()

    async def search(self, query: str, limit: int = 20) -> list[MemoryItem]:
        q = (
            select(MemoryItem)
            .where(
                MemoryItem.hub_id == self.hub_id,
                MemoryItem.user_id == self.user_id,
                MemoryItem.deleted.is_(False),
                or_(MemoryItem.content.ilike(f"%{query}%"), MemoryItem.key.ilike(f"%{query}%")),
            )
            .limit(limit)
        )
        result = await self.session.execute(q)
        return list(result.scalars().all())

    async def forget(self, item_id: uuid.UUID) -> bool:
        result = await self.session.execute(
            select(MemoryItem).where(
                MemoryItem.id == item_id,
                MemoryItem.hub_id == self.hub_id,
                MemoryItem.user_id == self.user_id,
            )
        )
        item = result.scalar_one_or_none()
        if not item:
            return False
        item.deleted = True
        await self.session.flush()
        return True

    async def forget_by_key(self, *, scope: str, key: str) -> bool:
        item = await self._find_by_key(scope, key, None)
        if not item:
            return False
        item.deleted = True
        await self.session.flush()
        return True

    async def forget_knowledge_matching(self, query: str) -> int:
        """Soft-delete knowledge items matching key/content (ilike)."""
        q = (query or "").strip()
        if not q:
            return 0
        result = await self.session.execute(
            select(MemoryItem).where(
                MemoryItem.hub_id == self.hub_id,
                MemoryItem.user_id == self.user_id,
                MemoryItem.deleted.is_(False),
                MemoryItem.scope == "knowledge",
                or_(MemoryItem.key.ilike(f"%{q}%"), MemoryItem.content.ilike(f"%{q}%")),
            )
        )
        items = list(result.scalars().all())
        for item in items:
            item.deleted = True
        await self.session.flush()
        return len(items)

    async def get_profile(self) -> WorkingProfile:
        item = await self._find_by_key("profile", self.PROFILE_KEY, None)
        if not item:
            return WorkingProfile()
        return WorkingProfile.from_yaml(item.content)

    async def save_profile(self, profile: WorkingProfile) -> MemoryItem:
        return await self.upsert(
            scope="profile",
            key=self.PROFILE_KEY,
            content=profile.to_yaml(),
            meta={"kind": "working_profile"},
        )

    async def profile_prompt(self) -> str:
        profile = await self.get_profile()
        return profile.to_prompt_block()
