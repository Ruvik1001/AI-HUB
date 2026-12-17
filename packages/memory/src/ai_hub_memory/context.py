"""Rolling dialog context: per-chat hot window + summary; user-wide knowledge.

Identity
--------
Same Hub user (Web login / Telegram /link / VS Code token) shares:
  - durable **knowledge** atoms
  - Working Profile
Each **conversation** (subject chat) has its own:
  - hot message window
  - rolling summary
So TG ↔ Web ↔ VS see one person, but can keep separate topic threads.
"""

from __future__ import annotations

import json
import logging
import os
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Awaitable, Callable

from ai_hub_core.models import MemoryItem, Message
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ai_hub_memory.service import MemoryService

logger = logging.getLogger("ai_hub_memory.context")

HOT_WINDOW = int(os.getenv("CHAT_HOT_WINDOW", "12"))
COMPACT_TRIGGER = int(os.getenv("CHAT_COMPACT_TRIGGER", "18"))
SUMMARY_SCOPE = "dialog_summary"
KNOWLEDGE_SCOPE = "knowledge"

SummarizeFn = Callable[[str], Awaitable[str]]

_COMPACT_PROMPT = """Ты — компрессор памяти AI Hub. На входе старые реплики ОДНОГО чата и текущее summary этого чата.
Задача: обновить память **объективно и экономно**.

Правила:
1. В rolling_summary оставляй ТОЛЬКО то, что ещё полезно в ЭТОМ чате:
   - открытые темы / незаконченные задачи;
   - факты и решения, нужные продолжению треда;
   - имена/сущности, важные для темы чата.
2. НЕ тащи разовые справки: погода, курс, «который час», одноразовый docker ps,
   приветствия, abort без последствий, сырые tool/DSML дампы.
3. knowledge[] — атомы на будущего пользователя (общие между чатами/платформами).
   Только durable личные/проектные факты. Для разового — [].
4. topics — 1–5 тегов для поиска.
5. Ответ СТРОГО JSON без markdown:
{{"rolling_summary":"...","knowledge":[{{"key":"slug","content":"...","topics":["a","b"]}}]}}

Текущее summary чата:
{summary}

Новый кусок диалога для сжатия:
{transcript}
"""


@dataclass
class BuiltContext:
    messages: list[dict] = field(default_factory=list)
    system_extra: str = ""
    compacted: bool = False
    knowledge_hits: int = 0
    hot_count: int = 0
    summary_chars: int = 0
    conversation_id: str = ""


def _summary_key(conversation_id: uuid.UUID) -> str:
    return f"conv:{conversation_id}"


def _tokenize(text: str) -> set[str]:
    parts = re.findall(r"[a-zA-Zа-яА-ЯёЁ0-9_]{3,}", (text or "").lower())
    stop = {
        "это", "как", "что", "для", "или", "the", "and", "you", "мне", "меня",
        "есть", "был", "была", "были", "пожалуйста", "просто", "очень", "также",
        "если", "when", "with", "from",
    }
    return {p for p in parts if p not in stop}


# Explicit user intent — don't wait for compaction (~18 msgs) to store durable facts.
_REMEMBER_HEAD = re.compile(
    r"(?is)^\s*(?:пожалуйста[,!\s]*)?"
    r"(?:запомни(?:\s+пожалуйста)?|remember(?:\s+that)?|сохрани\s+в\s+память|"
    r"запиши\s+в\s+память|выучи|note\s+that)\s*[:\-–—,]?\s*(?:что\s+)?(.+)\s*$"
)
_REMEMBER_INLINE = re.compile(
    r"(?is)(?:^|[.!?]\s+)(?:пожалуйста[,!\s]*)?"
    r"(?:запомни(?:\s+пожалуйста)?|remember(?:\s+that)?|сохрани\s+в\s+память)\s*"
    r"[:\-–—,]?\s*(?:что\s+)?(.+?)(?:\s*$|[.!?]\s)"
)


def extract_remember_payloads(text: str) -> list[str]:
    """Pull durable facts from explicit remember phrases in user text."""
    raw = (text or "").strip()
    if not raw:
        return []
    out: list[str] = []
    m = _REMEMBER_HEAD.match(raw)
    if m:
        payload = (m.group(1) or "").strip(" \t\r\n\"'«»")
        if len(payload) >= 3:
            out.append(payload[:1500])
            return out
    for m in _REMEMBER_INLINE.finditer(raw):
        payload = (m.group(1) or "").strip(" \t\r\n\"'«»")
        if len(payload) >= 3:
            out.append(payload[:1500])
    # de-dupe preserve order
    seen: set[str] = set()
    uniq: list[str] = []
    for p in out:
        key = p.lower()
        if key in seen:
            continue
        seen.add(key)
        uniq.append(p)
    return uniq


class DialogContextService:
    def __init__(
        self,
        session: AsyncSession,
        hub_id: str,
        user_id: uuid.UUID,
        *,
        summarize: SummarizeFn | None = None,
    ):
        self.session = session
        self.hub_id = hub_id
        self.user_id = user_id
        self.mem = MemoryService(session, hub_id, user_id)
        self.summarize = summarize

    async def _load_messages(
        self,
        conversation_id: uuid.UUID,
        *,
        limit: int = 200,
    ) -> list[Message]:
        result = await self.session.execute(
            select(Message)
            .where(
                Message.hub_id == self.hub_id,
                Message.user_id == self.user_id,
                Message.conversation_id == conversation_id,
            )
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        return list(reversed(list(result.scalars().all())))

    async def get_summary(self, conversation_id: uuid.UUID) -> str:
        item = await self.mem._find_by_key(SUMMARY_SCOPE, _summary_key(conversation_id), None)
        return (item.content if item else "") or ""

    async def context_status(self, conversation_id: uuid.UUID) -> dict:
        """Hot window + rolling summary fill for UI/Telegram /context."""
        rows = await self._load_messages(
            conversation_id, limit=max(HOT_WINDOW, COMPACT_TRIGGER) + 5
        )
        hot = rows[-HOT_WINDOW:] if rows else []
        summary = await self.get_summary(conversation_id)
        total = len(rows)
        fill = min(100, int(round(100 * total / max(COMPACT_TRIGGER, 1))))
        lines: list[str] = []
        for m in hot:
            role = (m.role or "?")[:3]
            text = (m.content or "").replace("\n", " ").strip()
            if len(text) > 180:
                text = text[:180] + "…"
            lines.append(f"{role}: {text}")
        return {
            "conversation_id": str(conversation_id),
            "hot_window": HOT_WINDOW,
            "compact_trigger": COMPACT_TRIGGER,
            "message_count": total,
            "hot_count": len(hot),
            "fill_pct": fill,
            "will_compact_soon": total >= max(COMPACT_TRIGGER - 2, 1),
            "summary_chars": len(summary or ""),
            "summary": (summary or "")[:2500],
            "uncompressed_preview": lines,
            "note": (
                "uncompressed = последние реплики в горячем окне до сжатия; "
                "summary = уже сжатая память этого чата; knowledge — отдельно (/memory)."
            ),
        }

    async def save_summary(self, conversation_id: uuid.UUID, text: str) -> None:
        await self.mem.upsert(
            scope=SUMMARY_SCOPE,
            key=_summary_key(conversation_id),
            content=(text or "").strip(),
            meta={
                "kind": "rolling_summary",
                "conversation_id": str(conversation_id),
                "updated_at": datetime.now(UTC).isoformat(),
            },
        )

    async def clear_summary(self, conversation_id: uuid.UUID | None = None) -> None:
        if conversation_id:
            await self.save_summary(conversation_id, "")
            return
        # legacy sticky key
        await self.mem.upsert(
            scope=SUMMARY_SCOPE,
            key="sticky",
            content="",
            meta={"kind": "rolling_summary"},
        )

    async def add_knowledge(
        self,
        *,
        key: str,
        content: str,
        topics: list[str] | None = None,
        source: str = "compact",
        conversation_id: uuid.UUID | None = None,
    ) -> MemoryItem:
        slug = re.sub(r"[^a-zA-Zа-яА-Я0-9_-]+", "-", (key or "fact").lower()).strip("-")[:80]
        return await self.mem.upsert(
            scope=KNOWLEDGE_SCOPE,
            key=slug or f"k-{uuid.uuid4().hex[:8]}",
            content=content.strip(),
            meta={
                "kind": "durable",
                "topics": topics or [],
                "source": source,
                "conversation_id": str(conversation_id) if conversation_id else None,
                "updated_at": datetime.now(UTC).isoformat(),
            },
        )

    async def ingest_explicit_remember(
        self,
        text: str,
        *,
        conversation_id: uuid.UUID | None = None,
    ) -> list[MemoryItem]:
        """Persist facts when the user explicitly says «запомни…» / remember…"""
        saved: list[MemoryItem] = []
        for payload in extract_remember_payloads(text):
            tokens = list(_tokenize(payload))
            key = "-".join(tokens[:4]) if tokens else f"note-{uuid.uuid4().hex[:6]}"
            item = await self.add_knowledge(
                key=key,
                content=payload,
                topics=tokens[:5],
                source="explicit",
                conversation_id=conversation_id,
            )
            saved.append(item)
            logger.info("explicit knowledge saved key=%s chars=%d", item.key, len(payload))
        return saved

    async def recall(self, query: str, *, limit: int = 6) -> list[MemoryItem]:
        q = (query or "").strip()
        if not q:
            return []
        tokens = list(_tokenize(q))[:12]
        if not tokens:
            return [
                i for i in await self.mem.search(q[:80], limit=limit) if i.scope == KNOWLEDGE_SCOPE
            ]
        clauses = []
        for t in tokens[:8]:
            like = f"%{t}%"
            clauses.append(MemoryItem.content.ilike(like))
            clauses.append(MemoryItem.key.ilike(like))
        result = await self.session.execute(
            select(MemoryItem)
            .where(
                MemoryItem.hub_id == self.hub_id,
                MemoryItem.user_id == self.user_id,
                MemoryItem.deleted.is_(False),
                MemoryItem.scope == KNOWLEDGE_SCOPE,
                or_(*clauses),
            )
            .order_by(MemoryItem.updated_at.desc())
            .limit(limit)
        )
        hits = list(result.scalars().all())
        if hits:
            return hits
        return [
            i
            for i in await self.mem.search(tokens[0], limit=limit)
            if i.scope == KNOWLEDGE_SCOPE
        ]

    def _msg_to_dict(self, m: Message) -> dict | None:
        role = m.role if m.role in {"user", "assistant", "system"} else "user"
        content = (m.content or "").strip()
        if not content:
            return None
        low = content.lower()
        if role == "assistant" and ("invoke name=" in low or "dsml" in low):
            content = content[:400] + ("…" if len(content) > 400 else "")
        return {"role": role, "content": content[:5000]}

    def _is_compacted(self, m: Message) -> bool:
        return bool((m.meta or {}).get("compacted"))

    async def _mark_compacted(self, rows: list[Message]) -> None:
        now = datetime.now(UTC).isoformat()
        for m in rows:
            meta = dict(m.meta or {})
            meta["compacted"] = True
            meta["compacted_at"] = now
            m.meta = meta
            flag_modified(m, "meta")
        await self.session.flush()

    async def maybe_compact(self, conversation_id: uuid.UUID, rows: list[Message]) -> bool:
        if not self.summarize or len(rows) <= HOT_WINDOW:
            return False
        older = rows[:-HOT_WINDOW]
        cold = [m for m in older if not self._is_compacted(m)]
        if len(cold) < max(4, COMPACT_TRIGGER - HOT_WINDOW):
            return False

        batch = cold[: max(8, len(cold) - 2)]
        transcript = "\n".join(
            f"{m.role.upper()[:1]}: {(m.content or '')[:1200]}" for m in batch
        )
        prev = await self.get_summary(conversation_id)
        prompt = _COMPACT_PROMPT.format(
            summary=prev or "(пусто)",
            transcript=transcript[:12000],
        )
        try:
            raw = await self.summarize(prompt)
        except Exception:  # noqa: BLE001
            logger.exception("compact summarize failed")
            return False

        data = _parse_compact_json(raw)
        new_summary = (data.get("rolling_summary") or prev or "").strip()
        if new_summary:
            if len(new_summary) > 2500:
                new_summary = new_summary[:2500].rsplit(" ", 1)[0] + "…"
            await self.save_summary(conversation_id, new_summary)

        for atom in data.get("knowledge") or []:
            if not isinstance(atom, dict):
                continue
            content = str(atom.get("content") or "").strip()
            if len(content) < 12:
                continue
            await self.add_knowledge(
                key=str(atom.get("key") or content[:40]),
                content=content[:1500],
                topics=[str(t)[:40] for t in (atom.get("topics") or [])[:6]],
                conversation_id=conversation_id,
            )

        await self._mark_compacted(batch)
        logger.info(
            "compacted conv=%s msgs=%d summary_chars=%d",
            conversation_id,
            len(batch),
            len(new_summary),
        )
        return True

    async def build(
        self,
        *,
        conversation_id: uuid.UUID,
        user_text: str,
        chat_title: str = "",
    ) -> BuiltContext:
        scan = int(os.getenv("CHAT_HISTORY_SCAN", "120"))
        rows = await self._load_messages(conversation_id, limit=scan)
        compacted = await self.maybe_compact(conversation_id, rows)
        if compacted:
            rows = await self._load_messages(conversation_id, limit=scan)

        hot_msgs: list[dict] = []
        for m in rows[-HOT_WINDOW:]:
            d = self._msg_to_dict(m)
            if d:
                hot_msgs.append(d)

        summary = await self.get_summary(conversation_id)
        hits = await self.recall(user_text, limit=5)

        title = chat_title or "chat"
        parts = [
            "# Dialog memory\n"
            f"Активный чат: «{title}» (`{conversation_id}`).\n"
            "Горячее окно и rolling summary — **этого чата**. "
            "Knowledge — **общие** для пользователя (все платформы/чаты). "
            "Разовые справки в summary не копятся."
        ]
        if summary:
            parts.append(f"## Rolling summary (этот чат)\n{summary}")
        if hits:
            lines = ["## Relevant knowledge (user-wide)"]
            for h in hits:
                topics = ",".join((h.meta or {}).get("topics") or [])
                tag = f" [{topics}]" if topics else ""
                lines.append(f"- ({h.key}){tag}: {h.content[:500]}")
            parts.append("\n".join(lines))

        return BuiltContext(
            messages=hot_msgs,
            system_extra="\n\n".join(parts),
            compacted=compacted,
            knowledge_hits=len(hits),
            hot_count=len(hot_msgs),
            summary_chars=len(summary),
            conversation_id=str(conversation_id),
        )


def _parse_compact_json(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if not text:
        return {}
    if "```" in text:
        m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
        if m:
            text = m.group(1)
    try:
        start = text.index("{")
        end = text.rindex("}") + 1
        data = json.loads(text[start:end])
        return data if isinstance(data, dict) else {}
    except (ValueError, json.JSONDecodeError):
        return {"rolling_summary": text[:2000], "knowledge": []}
