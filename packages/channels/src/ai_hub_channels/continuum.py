from __future__ import annotations

import uuid

from ai_hub_core.models import Conversation, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload


class ConversationService:
    def __init__(self, session: AsyncSession, hub_id: str, user_id: uuid.UUID):
        self.session = session
        self.hub_id = hub_id
        self.user_id = user_id

    async def create(
        self,
        *,
        title: str = "New chat",
        session_mode: str = "ask",
        agent_id: str | None = None,
        channel: str = "web",
        model_tier: str = "cheap",
    ) -> Conversation:
        conv = Conversation(
            hub_id=self.hub_id,
            user_id=self.user_id,
            title=title,
            session_mode=session_mode,
            agent_id=agent_id,
            channel=channel,
            model_tier=model_tier,
        )
        self.session.add(conv)
        await self.session.flush()
        return conv

    async def get(self, conversation_id: uuid.UUID) -> Conversation | None:
        result = await self.session.execute(
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(
                Conversation.id == conversation_id,
                Conversation.hub_id == self.hub_id,
                Conversation.user_id == self.user_id,
            )
        )
        return result.scalar_one_or_none()

    async def list(self, limit: int = 50) -> list[Conversation]:
        result = await self.session.execute(
            select(Conversation)
            .where(Conversation.hub_id == self.hub_id, Conversation.user_id == self.user_id)
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def add_message(
        self,
        conversation_id: uuid.UUID,
        *,
        role: str,
        content: str,
        channel: str = "web",
        meta: dict | None = None,
    ) -> Message | None:
        conv = await self.get(conversation_id)
        if not conv:
            return None
        msg = Message(
            conversation_id=conversation_id,
            hub_id=self.hub_id,
            user_id=self.user_id,
            role=role,
            content=content,
            channel=channel,
            meta=meta or {},
        )
        self.session.add(msg)
        await self.session.flush()
        return msg

    async def active_for_user(self) -> Conversation | None:
        items = await self.list(limit=1)
        return items[0] if items else None
