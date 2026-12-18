from __future__ import annotations

import uuid
from datetime import UTC, datetime

from ai_hub_core.models import Conversation, Message, User
from sqlalchemy import case, func, select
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
        sticky: bool = False,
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
        if sticky:
            await self.set_sticky(conv.id)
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
        # Explicit timestamps: Postgres now() is stable inside one transaction, so
        # user+assistant pairs otherwise share identical created_at and UI order flips.
        now = datetime.now(UTC)
        msg = Message(
            conversation_id=conversation_id,
            hub_id=self.hub_id,
            user_id=self.user_id,
            role=role,
            content=content,
            channel=channel,
            meta=meta or {},
            created_at=now,
        )
        self.session.add(msg)
        conv.updated_at = now
        await self.session.flush()
        return msg

    async def active_for_user(self) -> Conversation | None:
        items = await self.list(limit=1)
        return items[0] if items else None

    async def _user_row(self) -> User | None:
        result = await self.session.execute(
            select(User).where(User.hub_id == self.hub_id, User.id == self.user_id)
        )
        return result.scalar_one_or_none()

    async def set_sticky(self, conversation_id: uuid.UUID) -> None:
        user = await self._user_row()
        if user:
            user.active_conversation_id = conversation_id
            await self.session.flush()

    async def richest_thread(self) -> Conversation | None:
        """Thread with the most messages (recovers fat chats after fragmented creates)."""
        result = await self.session.execute(
            select(Conversation.id, func.count(Message.id).label("n"))
            .join(Message, Message.conversation_id == Conversation.id)
            .where(Conversation.hub_id == self.hub_id, Conversation.user_id == self.user_id)
            .group_by(Conversation.id)
            .order_by(func.count(Message.id).desc(), func.max(Message.created_at).desc())
            .limit(1)
        )
        row = result.first()
        if not row:
            return None
        return await self.get(row[0])

    async def continuum_for_user(self) -> Conversation | None:
        """Sticky thread, else richest history (fixes pre-continuum fragmented chats)."""
        user = await self._user_row()
        if user and user.active_conversation_id:
            sticky = await self.get(user.active_conversation_id)
            if sticky:
                return sticky
        richest = await self.richest_thread()
        if richest:
            await self.set_sticky(richest.id)
            return richest
        return await self.active_for_user()

    async def start_new(
        self,
        *,
        session_mode: str = "ask",
        channel: str = "telegram",
        title: str = "New chat",
    ) -> Conversation:
        return await self.create(
            title=title,
            session_mode=session_mode,
            channel=channel,
            sticky=True,
        )

    async def delete(self, conversation_id: uuid.UUID) -> bool:
        """Hard-delete conversation + messages; clear sticky if needed."""
        conv = await self.get(conversation_id)
        if not conv:
            return False
        user = await self._user_row()
        if user and user.active_conversation_id == conversation_id:
            user.active_conversation_id = None
        await self.session.delete(conv)
        await self.session.flush()
        # Prefer another thread as sticky
        nxt = await self.active_for_user()
        if nxt and user:
            user.active_conversation_id = nxt.id
            await self.session.flush()
        return True

    async def find_by_ref(self, ref: str) -> Conversation | None:
        """Switch by UUID, id prefix, or title (case-insensitive contains)."""
        raw = (ref or "").strip()
        if not raw:
            return None
        # Full UUID
        try:
            cid = uuid.UUID(raw)
            found = await self.get(cid)
            if found:
                return found
        except ValueError:
            pass
        # Prefix of UUID hex
        hexish = raw.replace("-", "").lower()
        if len(hexish) >= 6 and all(c in "0123456789abcdef" for c in hexish):
            items = await self.list(limit=50)
            for c in items:
                if str(c.id).replace("-", "").startswith(hexish):
                    return await self.get(c.id)
        # Title match
        result = await self.session.execute(
            select(Conversation)
            .where(
                Conversation.hub_id == self.hub_id,
                Conversation.user_id == self.user_id,
                Conversation.title.ilike(f"%{raw}%"),
            )
            .order_by(Conversation.updated_at.desc())
            .limit(1)
        )
        conv = result.scalar_one_or_none()
        return await self.get(conv.id) if conv else None

    def _rows_to_llm(self, rows: list[Message], *, limit: int) -> list[dict]:
        out: list[dict] = []
        for m in rows:
            role = m.role if m.role in {"user", "assistant", "system"} else "user"
            content = (m.content or "").strip()
            if not content:
                continue
            low = content.lower()
            if role == "assistant" and ("invoke name=" in low or "dsml" in low):
                content = content[:500] + ("…" if len(content) > 500 else "")
            out.append({"role": role, "content": content[:6000]})
        return out[-limit:]

    @staticmethod
    def _msg_order_desc():
        """Newest-first with stable tie-break (user before assistant on equal ts)."""
        role_ord = case(
            (Message.role == "user", 0),
            (Message.role == "assistant", 1),
            else_=2,
        )
        return (
            Message.created_at.desc(),
            role_ord.desc(),
            Message.id.desc(),
        )

    async def messages_for_ui(
        self,
        conversation_id: uuid.UUID,
        *,
        limit: int = 80,
    ) -> list[Message]:
        """Chronological messages for sidebar/web/VS UI (raw Message rows)."""
        result = await self.session.execute(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.hub_id == self.hub_id,
                Message.user_id == self.user_id,
            )
            .order_by(*self._msg_order_desc())
            .limit(limit)
        )
        return list(reversed(list(result.scalars().all())))

    async def history_for_llm(
        self,
        conversation_id: uuid.UUID,
        *,
        limit: int = 40,
    ) -> list[dict]:
        """Recent messages in one conversation as OpenAI-style chat turns."""
        result = await self.session.execute(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.hub_id == self.hub_id,
            )
            .order_by(*self._msg_order_desc())
            .limit(limit)
        )
        rows = list(reversed(list(result.scalars().all())))
        return self._rows_to_llm(rows, limit=limit)

    async def history_for_user(
        self,
        *,
        limit: int = 40,
    ) -> list[dict]:
        """Cross-thread continuum: last N messages for this user (any conversation).

        Needed because earlier Telegram turns each spawned a new conversation;
        without this, расклад/анкета context looked «forgotten» after errors.
        """
        result = await self.session.execute(
            select(Message)
            .where(Message.hub_id == self.hub_id, Message.user_id == self.user_id)
            .order_by(*self._msg_order_desc())
            .limit(limit)
        )
        rows = list(reversed(list(result.scalars().all())))
        return self._rows_to_llm(rows, limit=limit)
