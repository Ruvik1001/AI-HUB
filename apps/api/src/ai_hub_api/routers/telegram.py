from __future__ import annotations

import csv
import io
import os
import uuid
from datetime import UTC, datetime, timedelta

from ai_hub_agents.files_store import load_bytes, save_bytes, save_upload_for_llm
from ai_hub_agents.ssh_tool import execute_tool_call
from ai_hub_channels.continuum import ConversationService
from ai_hub_core.audit import write_audit
from ai_hub_core.auth import verify_password
from ai_hub_core.config import Settings, get_settings
from ai_hub_core.hub_control import HUB_CONTROL
from ai_hub_core.models import Role, UsageRecord, User
from ai_hub_core.tenancy import can_enable_operator_mode
from ai_hub_llm.router import BudgetGuard, UsageLedger
from ai_hub_memory.context import DialogContextService
from ai_hub_memory.service import MemoryService
from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db
from ai_hub_api.schemas import (
    ChatRequest,
)
from ai_hub_api.services.chat import chat as run_chat
from ai_hub_api.services.provisioning import consume_link_code, mint_link_code

router = APIRouter(tags=['telegram'])

@router.post("/api/v1/channels/telegram/link-code")
async def telegram_link_code(
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    code, hint, exp = mint_link_code(ctx.user.id)
    return {"code": code, "expires_hint": hint, "expires_at": exp.isoformat(), "usage": f"/link {code}"}


def require_bot(secret: str | None) -> None:
    expected = os.getenv("INTERNAL_BOT_SECRET", "dev-bot-secret")
    if secret != expected:
        raise HTTPException(401, "Invalid bot secret")


@router.post("/api/v1/channels/telegram/link")
async def telegram_link(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    require_bot(x_bot_secret)
    code = body.get("code")
    tg_id = body.get("telegram_user_id")
    user_id = consume_link_code(str(code) if code is not None else None)
    if not user_id:
        raise HTTPException(400, "Invalid or expired code")
    result = await session.execute(select(User).where(User.id == user_id, User.hub_id == settings.hub_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(404, "User not found")
    user.telegram_user_id = str(tg_id)
    await session.commit()
    return {"email": user.email}


async def user_by_telegram(session: AsyncSession, hub_id: str, tg_id: str) -> User:
    result = await session.execute(
        select(User).where(User.hub_id == hub_id, User.telegram_user_id == tg_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(404, "Telegram not linked")
    return user


@router.post("/api/v1/channels/telegram/control")
async def telegram_control(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    """Telegram /mode /operator /whoami without JWT (bot secret + tg user id)."""
    require_bot(x_bot_secret)
    user = await user_by_telegram(session, settings.hub_id, str(body.get("telegram_user_id")))
    action = str(body.get("action") or "").lower()
    hub = settings.load_hub_config()

    if action == "whoami":
        chat_title = None
        chat_id = str(user.active_conversation_id) if user.active_conversation_id else None
        if user.active_conversation_id:
            conv_svc = ConversationService(session, settings.hub_id, user.id)
            cur = await conv_svc.get(user.active_conversation_id)
            if cur:
                chat_title = cur.title
        return {
            "email": user.email,
            "role": user.role.value,
            "mode": user.default_session_mode,
            "voice_reply": getattr(user, "voice_reply_mode", None) or "mirror",
            "chat_id": chat_id,
            "chat_title": chat_title,
            "model_pref": getattr(user, "preferred_model_tier", None) or "auto",
            "thinking": getattr(user, "thinking_level", None) or "auto",
            "operator": bool(
                user.operator_mode_enabled
                and user.operator_mode_until
                and user.operator_mode_until > datetime.now(UTC)
            ),
            "operator_until": user.operator_mode_until.isoformat() if user.operator_mode_until else None,
            "lockdown": HUB_CONTROL.lockdown_status(),
            "active_count": len(HUB_CONTROL.list_active(hub_id=settings.hub_id)),
        }

    def _require_owner() -> None:
        if user.role != Role.OWNER:
            raise HTTPException(403, "Только owner")

    if action == "usage":
        _require_owner()
        days = int(body.get("days") or 30)
        days = max(1, min(days, 365))
        hub_cfg = settings.load_hub_config()
        guard = BudgetGuard(UsageLedger(session, settings.hub_id), hub_cfg.budgets)
        summary = await guard.usage_summary(user.id)
        since = datetime.now(UTC) - timedelta(days=days)
        q = select(UsageRecord).where(
            UsageRecord.hub_id == settings.hub_id,
            UsageRecord.created_at >= since,
        )
        result = await session.execute(q.order_by(UsageRecord.created_at.desc()).limit(5000))
        rows = list(result.scalars().all())
        payload = [
            {
                "id": str(r.id),
                "user_id": str(r.user_id),
                "model": r.model,
                "tier": r.tier,
                "session_mode": r.session_mode,
                "agent_id": r.agent_id or "",
                "prompt_tokens": r.prompt_tokens,
                "completion_tokens": r.completion_tokens,
                "cost_usd": r.cost_usd,
                "created_at": r.created_at.isoformat() if r.created_at else "",
            }
            for r in rows
        ]
        buf = io.StringIO()
        fields = list(payload[0].keys()) if payload else [
            "id",
            "user_id",
            "model",
            "tier",
            "session_mode",
            "agent_id",
            "prompt_tokens",
            "completion_tokens",
            "cost_usd",
            "created_at",
        ]
        writer = csv.DictWriter(buf, fieldnames=fields)
        writer.writeheader()
        for row in payload:
            writer.writerow(row)
        return {
            "ok": True,
            "summary": summary,
            "days": days,
            "rows": len(payload),
            "csv": buf.getvalue(),
            "filename": f"usage_{settings.hub_id}_{days}d.csv",
        }

    if action == "active":
        _require_owner()
        return {"ok": True, "active": HUB_CONTROL.list_active(hub_id=settings.hub_id)}

    if action == "abort":
        _require_owner()
        target = str(body.get("request_id") or body.get("id") or "").strip().lower()
        if target in {"", "all", "*"}:
            out = HUB_CONTROL.abort_all(hub_id=settings.hub_id)
            await write_audit(
                session,
                hub_id=settings.hub_id,
                user_id=user.id,
                action="hub.abort_all",
                details={"count": out.get("count")},
            )
            await session.commit()
            return out
        out = HUB_CONTROL.abort(target)
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="hub.abort",
            details={"request_id": target, "ok": out.get("ok")},
        )
        await session.commit()
        return out

    if action == "lock":
        _require_owner()
        reason = str(body.get("reason") or "emergency lockdown")
        state = HUB_CONTROL.lock(user_id=str(user.id), email=user.email, reason=reason)
        # Also abort everything in flight
        aborted = HUB_CONTROL.abort_all(hub_id=settings.hub_id)
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="hub.lock",
            details={"reason": reason, "aborted": aborted.get("count")},
        )
        await session.commit()
        return {"ok": True, "lockdown": state, "aborted": aborted}

    if action == "unlock":
        _require_owner()
        try:
            state = HUB_CONTROL.unlock(user_id=str(user.id))
        except PermissionError as exc:
            # Same owner role, but different locker — allow force if still owner
            if str(body.get("force") or "").lower() in {"1", "true", "yes"}:
                state = HUB_CONTROL.force_unlock_owner(user_id=str(user.id), email=user.email)
            else:
                raise HTTPException(403, str(exc)) from exc
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="hub.unlock",
            details=state,
        )
        await session.commit()
        return {"ok": True, "lockdown": state}

    if action == "voice":
        mode = str(body.get("mode") or "").lower()
        if mode not in {"off", "on", "mirror"}:
            raise HTTPException(400, "voice mode must be off|on|mirror")
        user.voice_reply_mode = mode
        await session.commit()
        return {"ok": True, "voice_reply": mode}

    if action == "model":
        from ai_hub_llm.prefs import VALID_TIERS

        pref = str(body.get("tier") or body.get("model") or "").lower()
        if pref not in VALID_TIERS:
            raise HTTPException(400, "model must be auto|nano|cheap|standard|strong")
        user.preferred_model_tier = pref
        await session.commit()
        return {"ok": True, "model_pref": pref}

    if action == "think":
        from ai_hub_llm.prefs import VALID_THINKING

        level = str(body.get("level") or body.get("thinking") or "").lower()
        if level not in VALID_THINKING:
            raise HTTPException(400, "think must be auto|minimal|low|medium|high")
        user.thinking_level = level
        await session.commit()
        return {"ok": True, "thinking": level}

    if action == "context":
        conv_svc = ConversationService(session, settings.hub_id, user.id)
        ref = str(body.get("ref") or "").strip()
        conv = await conv_svc.find_by_ref(ref) if ref else None
        if not conv and user.active_conversation_id:
            conv = await conv_svc.get(user.active_conversation_id)
        if not conv:
            raise HTTPException(404, "Нет активного чата. /chat new Тема")
        stats = await DialogContextService(session, settings.hub_id, user.id).context_status(
            conv.id
        )
        stats["title"] = conv.title
        return stats

    if action == "users":
        if user.role not in {Role.OWNER, Role.ADMIN}:
            raise HTTPException(403, "Только owner/admin")
        result = await session.execute(
            select(User).where(User.hub_id == settings.hub_id).order_by(User.created_at.asc())
        )
        rows = list(result.scalars().all())
        return {
            "ok": True,
            "users": [
                {
                    "id": str(u.id),
                    "email": u.email,
                    "display_name": u.display_name,
                    "role": u.role.value,
                    "is_active": bool(u.is_active),
                }
                for u in rows
            ],
        }

    if action == "user_set":
        if user.role not in {Role.OWNER, Role.ADMIN}:
            raise HTTPException(403, "Только owner/admin")
        from ai_hub_core.auth import hash_password

        email = str(body.get("email") or "").strip().lower()
        if not email:
            raise HTTPException(400, "email required")
        result = await session.execute(
            select(User).where(User.hub_id == settings.hub_id, User.email == email)
        )
        target = result.scalar_one_or_none()
        if not target:
            raise HTTPException(404, f"User not found: {email}")
        if target.id == user.id and body.get("is_active") is False:
            raise HTTPException(400, "Cannot disable yourself")
        if target.role == Role.OWNER and user.role != Role.OWNER:
            raise HTTPException(403, "Cannot modify owner")
        changes: dict = {}
        if body.get("password"):
            pwd = str(body.get("password"))
            if len(pwd) < 8:
                raise HTTPException(400, "password min 8")
            target.password_hash = hash_password(pwd)
            changes["password"] = "set"
        if "is_active" in body and body.get("is_active") is not None:
            target.is_active = bool(body.get("is_active"))
            changes["is_active"] = target.is_active
        if not changes:
            raise HTTPException(400, "nothing to update")
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="users.update",
            details={"email": email, **changes, "via": "telegram"},
        )
        await session.commit()
        return {"ok": True, "email": email, "changes": changes, "is_active": target.is_active}

    if action == "user_delete":
        if user.role not in {Role.OWNER, Role.ADMIN}:
            raise HTTPException(403, "Только owner/admin")
        email = str(body.get("email") or "").strip().lower()
        result = await session.execute(
            select(User).where(User.hub_id == settings.hub_id, User.email == email)
        )
        target = result.scalar_one_or_none()
        if not target:
            raise HTTPException(404, f"User not found: {email}")
        if target.id == user.id:
            raise HTTPException(400, "Cannot delete yourself")
        if target.role == Role.OWNER and user.role != Role.OWNER:
            raise HTTPException(403, "Cannot delete owner")
        await session.delete(target)
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="users.delete",
            details={"email": email, "via": "telegram"},
        )
        await session.commit()
        return {"ok": True, "deleted": email}

    if action == "invite":
        from ai_hub_api.services.provisioning import create_invited_user

        return await create_invited_user(
            session,
            settings,
            user,
            email=str(body.get("email") or ""),
            password=str(body.get("password") or "") or None,
            display_name=str(body.get("display_name") or "") or None,
            role_raw=str(body.get("role") or "member"),
            with_link=bool(body.get("with_link", True)),
            with_tokens=bool(body.get("with_tokens", False)),
            via="telegram",
        )

    if action == "link_code":
        from ai_hub_api.services.provisioning import link_code_for_email, mint_link_code

        email = str(body.get("email") or "").strip()
        if not email or email.lower() == user.email.lower():
            code, hint, exp = mint_link_code(user.id)
            return {
                "ok": True,
                "email": user.email,
                "link_code": code,
                "expires_hint": hint,
                "expires_at": exp.isoformat(),
                "usage": f"/link {code}",
            }
        return await link_code_for_email(session, settings, user, email, via="telegram")

    if action == "issue_tokens":
        from ai_hub_api.services.provisioning import tokens_for_email

        email = str(body.get("email") or "").strip()
        if not email:
            raise HTTPException(400, "email required: /token user@email.com")
        return await tokens_for_email(session, settings, user, email, via="telegram")

    if action == "deliver":
        import asyncio

        from ai_hub_agents.local_jobs import run_local_tool

        text = str(body.get("text") or "").strip()
        if not text:
            raise HTTPException(400, "text required")
        return await asyncio.to_thread(
            run_local_tool,
            "device_deliver",
            {
                "title": str(body.get("title") or "AI Hub · Telegram"),
                "text": text[:20000],
                "path": body.get("path"),
            },
            user_id=str(user.id),
            hub_id=settings.hub_id,
        )

    if action == "rename":
        conv_svc = ConversationService(session, settings.hub_id, user.id)
        ref = str(body.get("ref") or "").strip()
        title = str(body.get("title") or "").strip()[:120]
        if not title:
            raise HTTPException(400, "title required")
        conv = await conv_svc.find_by_ref(ref) if ref else None
        if not conv and user.active_conversation_id:
            conv = await conv_svc.get(user.active_conversation_id)
        if not conv:
            raise HTTPException(404, "Chat not found")
        conv.title = title
        await session.commit()
        return {"ok": True, "conversation_id": str(conv.id), "title": conv.title}

    if action == "newchat":
        conv_svc = ConversationService(session, settings.hub_id, user.id)
        title = str(body.get("title") or "").strip() or "Новый чат"
        conv = await conv_svc.start_new(
            session_mode=user.default_session_mode or "ask",
            channel="telegram",
            title=title[:120],
        )
        await session.commit()
        return {
            "ok": True,
            "conversation_id": str(conv.id),
            "title": conv.title,
            "note": "new subject chat; knowledge (user-wide) kept",
        }

    if action == "chats":
        conv_svc = ConversationService(session, settings.hub_id, user.id)
        items = await conv_svc.list(limit=20)
        sticky = str(user.active_conversation_id) if user.active_conversation_id else None
        return {
            "ok": True,
            "active_id": sticky,
            "chats": [
                {
                    "id": str(c.id),
                    "title": c.title,
                    "channel": c.channel,
                    "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                    "active": sticky == str(c.id),
                }
                for c in items
            ],
        }

    if action == "chat_switch":
        conv_svc = ConversationService(session, settings.hub_id, user.id)
        ref = str(body.get("ref") or "").strip()
        if not ref:
            raise HTTPException(400, "ref required (id or title)")
        conv = await conv_svc.find_by_ref(ref)
        if not conv:
            raise HTTPException(404, f"Chat not found: {ref}")
        await conv_svc.set_sticky(conv.id)
        await session.commit()
        return {
            "ok": True,
            "conversation_id": str(conv.id),
            "title": conv.title,
        }

    if action == "chat_delete":
        conv_svc = ConversationService(session, settings.hub_id, user.id)
        ref = str(body.get("ref") or "").strip()
        if not ref:
            # delete active chat
            if not user.active_conversation_id:
                raise HTTPException(400, "Нет активного чата. Укажите: /chat delete Имя")
            conv = await conv_svc.get(user.active_conversation_id)
        else:
            conv = await conv_svc.find_by_ref(ref)
        if not conv:
            raise HTTPException(404, f"Chat not found: {ref or 'active'}")
        cid = conv.id
        title = conv.title
        await DialogContextService(session, settings.hub_id, user.id).clear_summary(cid)
        # soft-delete dialog_summary already cleared; remove knowledge tagged with this conv? keep user knowledge
        ok = await conv_svc.delete(cid)
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="chat.delete",
            details={"conversation_id": str(cid), "title": title},
        )
        await session.commit()
        sticky = str(user.active_conversation_id) if user.active_conversation_id else None
        return {
            "ok": ok,
            "deleted_id": str(cid),
            "title": title,
            "active_id": sticky,
        }

    if action == "memory_add":
        content = str(body.get("content") or body.get("text") or "").strip()
        if len(content) < 3:
            raise HTTPException(400, "Укажите факт: /memory add … или /remember …")
        key = str(body.get("key") or "").strip()
        ctx_mem = DialogContextService(session, settings.hub_id, user.id)
        # Prefer full-sentence remember parser; else store raw content
        saved = await ctx_mem.ingest_explicit_remember(
            f"запомни {content}" if not content.lower().startswith(("запомни", "remember")) else content,
            conversation_id=user.active_conversation_id,
        )
        if not saved:
            item = await ctx_mem.add_knowledge(
                key=key or content[:40],
                content=content[:1500],
                topics=[],
                source="telegram_cmd",
                conversation_id=user.active_conversation_id,
            )
            saved = [item]
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="memory.add",
            details={"keys": [i.key for i in saved], "count": len(saved)},
        )
        await session.commit()
        return {
            "ok": True,
            "saved": len(saved),
            "knowledge": [
                {"id": str(i.id), "key": i.key, "content": i.content[:400]} for i in saved
            ],
        }

    if action == "memory_delete":
        mem = MemoryService(session, settings.hub_id, user.id)
        key = str(body.get("key") or "").strip()
        query = str(body.get("query") or "").strip()
        if key:
            ok = await mem.forget_by_key(scope="knowledge", key=key)
            # also try exact id
            if not ok:
                try:
                    ok = await mem.forget(uuid.UUID(key))
                except ValueError:
                    ok = False
            await write_audit(
                session,
                hub_id=settings.hub_id,
                user_id=user.id,
                action="memory.delete",
                details={"key": key, "ok": ok},
            )
            await session.commit()
            return {"ok": ok, "deleted": 1 if ok else 0, "key": key}
        if query:
            n = await mem.forget_knowledge_matching(query)
            await write_audit(
                session,
                hub_id=settings.hub_id,
                user_id=user.id,
                action="memory.delete_match",
                details={"query": query, "count": n},
            )
            await session.commit()
            return {"ok": n > 0, "deleted": n, "query": query}
        raise HTTPException(400, "Укажите key или query")

    if action == "memory":
        conv_svc = ConversationService(session, settings.hub_id, user.id)
        ctx_mem = DialogContextService(session, settings.hub_id, user.id)
        sticky_id = user.active_conversation_id
        if not sticky_id:
            cont = await conv_svc.continuum_for_user()
            sticky_id = cont.id if cont else None
        summary = await ctx_mem.get_summary(sticky_id) if sticky_id else ""
        q = str(body.get("query") or "").strip()
        if q:
            hits = await ctx_mem.recall(q, limit=10)
        else:
            from ai_hub_core.models import MemoryItem
            from sqlalchemy import select as sq

            result = await session.execute(
                sq(MemoryItem)
                .where(
                    MemoryItem.hub_id == settings.hub_id,
                    MemoryItem.user_id == user.id,
                    MemoryItem.deleted.is_(False),
                    MemoryItem.scope == "knowledge",
                )
                .order_by(MemoryItem.updated_at.desc())
                .limit(15)
            )
            hits = list(result.scalars().all())
        return {
            "ok": True,
            "conversation_id": str(sticky_id) if sticky_id else None,
            "summary": summary or "(пусто)",
            "knowledge": [
                {
                    "id": str(h.id),
                    "key": h.key,
                    "content": h.content[:400],
                    "topics": (h.meta or {}).get("topics") or [],
                }
                for h in hits
            ],
        }

    if action == "mode":
        mode = str(body.get("mode") or "").lower()
        if mode not in {"ask", "plan", "agent", "debug", "multitask"}:
            raise HTTPException(400, "mode must be ask|plan|agent|debug|multitask")
        user.default_session_mode = mode
        conv_svc = ConversationService(session, settings.hub_id, user.id)
        conv = await conv_svc.active_for_user()
        if conv:
            conv.session_mode = mode
        await session.commit()
        return {"ok": True, "mode": mode}

    if action == "operator_on":
        if not can_enable_operator_mode(
            role=user.role.value,
            hub_mode=hub.mode,
            allowed_roles=hub.operator_roles,
        ):
            raise HTTPException(403, "Operator Mode not allowed for your role")
        password = str(body.get("password") or "")
        if not verify_password(password, user.password_hash):
            raise HTTPException(401, "Bad password")
        ttl = int(body.get("ttl_minutes") or 60)
        user.operator_mode_enabled = True
        user.operator_mode_until = datetime.now(UTC) + timedelta(minutes=ttl)
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="operator.enable",
            details={"ttl_minutes": ttl, "channel": "telegram"},
        )
        await session.commit()
        return {"ok": True, "operator": True, "until": user.operator_mode_until.isoformat()}

    if action == "operator_off":
        user.operator_mode_enabled = False
        user.operator_mode_until = None
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="operator.disable",
            details={"channel": "telegram"},
        )
        await session.commit()
        return {"ok": True, "operator": False}

    raise HTTPException(400, "Unknown action")


def voice_reply_payload(reply: str, *, want_voice: bool) -> dict:
    if not want_voice or not reply.strip():
        return {"voice": False}
    try:
        from ai_hub_voice import synthesize_ogg_opus

        audio = synthesize_ogg_opus(reply)
        if not audio:
            return {"voice": False, "voice_error": "empty_tts"}
        return {"voice": True, "audio_hex": audio.hex()}
    except Exception as exc:  # noqa: BLE001 — surface TTS failure to bot without 500
        return {"voice": False, "voice_error": str(exc)}


@router.post("/api/v1/channels/telegram/message")
async def telegram_message(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    """Telegram continuum — same Operator/tools path as Web chat."""
    require_bot(x_bot_secret)
    user = await user_by_telegram(session, settings.hub_id, str(body.get("telegram_user_id")))
    from ai_hub_voice import detect_voice_intent, should_reply_with_voice

    intent = detect_voice_intent(str(body.get("text") or ""))
    text = intent.text
    ctx = AuthContext(user=user, hub_id=settings.hub_id, role=user.role)
    op_on = bool(
        user.operator_mode_enabled
        and user.operator_mode_until
        and user.operator_mode_until > datetime.now(UTC)
    )
    mode = "agent" if op_on else (user.default_session_mode or "ask")
    resp = await run_chat(
        ChatRequest(
            message=text,
            session_mode=mode,
            channel="telegram",
            auto_route=True,
        ),
        ctx=ctx,
        session=session,
        settings=settings,
    )
    want_voice = should_reply_with_voice(
        mode=getattr(user, "voice_reply_mode", None) or "mirror",
        input_was_voice=False,
        force_voice=intent.force_voice,
        force_text=intent.force_text,
    )
    out = {
        "reply": resp.reply,
        "conversation_id": str(resp.conversation_id),
        "mode": mode,
        "operator": op_on,
        "voice_reply_mode": getattr(user, "voice_reply_mode", None) or "mirror",
        "pending_approvals": resp.pending_approvals or [],
        "model": resp.model,
        "tier": resp.tier,
        "provider": resp.provider,
        "thinking_level": resp.thinking_level,
        "model_pref": resp.model_pref,
        "prompt_tokens": resp.prompt_tokens,
        "completion_tokens": resp.completion_tokens,
        "cost_usd": resp.cost_usd,
        "usage_footer": resp.usage_footer,
        "attachments": resp.attachments or [],
        "tool_trace": resp.tool_trace or [],
        "reasoning": resp.reasoning,
        "suggested_mode": getattr(resp, "suggested_mode", None),
        "suggested_mode_reason": getattr(resp, "suggested_mode_reason", None),
    }
    # Don't TTS approval prompts — text + buttons only
    if not (resp.pending_approvals or []):
        out.update(voice_reply_payload(resp.reply, want_voice=want_voice))
    else:
        out["voice"] = False
    return out


@router.post("/api/v1/channels/telegram/approve")
async def telegram_approve(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    """Approve or reject a pending dangerous Operator action."""
    require_bot(x_bot_secret)
    user = await user_by_telegram(session, settings.hub_id, str(body.get("telegram_user_id")))
    from ai_hub_agents.approvals import reject_pending, take_pending

    approval_id = str(body.get("approval_id") or "")
    decision = str(body.get("decision") or "").lower()
    if decision in {"reject", "deny", "no", "0", "false"}:
        ok = reject_pending(approval_id, user_id=str(user.id))
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="operator.approve.reject",
            details={"approval_id": approval_id, "ok": ok},
        )
        await session.commit()
        return {"ok": ok, "decision": "reject", "message": "Отклонено." if ok else "Заявка не найдена/истекла."}

    pending = take_pending(approval_id, user_id=str(user.id))
    if not pending:
        return {"ok": False, "decision": "approve", "message": "Заявка не найдена или истекла (15 мин)."}

    result = execute_tool_call(
        pending.tool,
        {"host": pending.host, "command": pending.command, **(pending.meta or {})},
        user_id=str(user.id),
        hub_id=settings.hub_id,
        channel="telegram",
        approved=True,
        role=user.role.value if hasattr(user.role, "value") else str(user.role),
        operator_mode=bool(
            user.operator_mode_enabled
            and user.operator_mode_until
            and user.operator_mode_until > datetime.now(UTC)
        ),
    )
    await write_audit(
        session,
        hub_id=settings.hub_id,
        user_id=user.id,
        action="operator.approve.execute",
        details={
            "approval_id": approval_id,
            "host": pending.host,
            "command": pending.command[:500],
            "ok": result.get("ok"),
            "exit_code": result.get("exit_code"),
        },
    )
    await session.commit()

    stdout = (result.get("stdout") or "")[-3500:]
    stderr = (result.get("stderr") or "")[-1500:]
    err = result.get("error") or ""
    parts = [
        f"{'✅ Выполнено' if result.get('ok') else '⚠️ Ошибка'} на `{pending.host}`",
        f"```\n{pending.command}\n```",
    ]
    if stdout:
        parts.append(f"stdout:\n```\n{stdout}\n```")
    if stderr:
        parts.append(f"stderr:\n```\n{stderr}\n```")
    if err:
        parts.append(f"error: {err}")
    return {
        "ok": bool(result.get("ok")),
        "decision": "approve",
        "message": "\n".join(parts),
        "result": {k: result.get(k) for k in ("ok", "exit_code", "error", "host")},
    }


@router.post("/api/v1/channels/telegram/voice")
async def telegram_voice(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    require_bot(x_bot_secret)
    user = await user_by_telegram(session, settings.hub_id, str(body.get("telegram_user_id")))
    from ai_hub_voice import detect_voice_intent, should_reply_with_voice, transcribe_audio

    raw_hex = str(body.get("audio_b64") or body.get("audio_hex") or "")
    try:
        audio = bytes.fromhex(raw_hex) if raw_hex else b""
    except ValueError as exc:
        raise HTTPException(400, "audio must be hex-encoded") from exc

    try:
        transcript = transcribe_audio(audio, language=os.getenv("WHISPER_LANGUAGE", "ru") or None)
    except Exception as exc:  # noqa: BLE001
        import logging

        logging.getLogger("ai_hub_api.voice").exception("STT failed")
        raise HTTPException(502, f"STT failed: {exc}") from exc
    if not transcript:
        transcript = "(пустое голосовое — не разобрал речь)"

    intent = detect_voice_intent(transcript)
    ctx = AuthContext(user=user, hub_id=settings.hub_id, role=user.role)
    op_on = bool(
        user.operator_mode_enabled
        and user.operator_mode_until
        and user.operator_mode_until > datetime.now(UTC)
    )
    mode = "agent" if op_on else (user.default_session_mode or "ask")
    resp = await run_chat(
        ChatRequest(
            message=intent.text,
            session_mode=mode,
            channel="telegram",
            auto_route=True,
        ),
        ctx=ctx,
        session=session,
        settings=settings,
    )
    want_voice = should_reply_with_voice(
        mode=getattr(user, "voice_reply_mode", None) or "mirror",
        input_was_voice=True,
        force_voice=intent.force_voice,
        force_text=intent.force_text,
    )
    out = {
        "transcript": transcript,
        "reply": resp.reply,
        "conversation_id": str(resp.conversation_id),
        "mode": mode,
        "operator": op_on,
        "voice_reply_mode": getattr(user, "voice_reply_mode", None) or "mirror",
        "pending_approvals": resp.pending_approvals or [],
        "model": resp.model,
        "tier": resp.tier,
        "provider": resp.provider,
        "thinking_level": resp.thinking_level,
        "model_pref": resp.model_pref,
        "prompt_tokens": resp.prompt_tokens,
        "completion_tokens": resp.completion_tokens,
        "cost_usd": resp.cost_usd,
        "usage_footer": resp.usage_footer,
        "tool_trace": resp.tool_trace or [],
        "reasoning": resp.reasoning,
        "suggested_mode": getattr(resp, "suggested_mode", None),
        "suggested_mode_reason": getattr(resp, "suggested_mode_reason", None),
    }
    if not (resp.pending_approvals or []):
        out.update(voice_reply_payload(resp.reply, want_voice=want_voice))
    else:
        out["voice"] = False
    out["attachments"] = resp.attachments or []
    return out


def tg_chat_out(resp, *, mode: str, op_on: bool, user: User) -> dict:
    return {
        "reply": resp.reply,
        "conversation_id": str(resp.conversation_id),
        "mode": mode,
        "operator": op_on,
        "voice_reply_mode": getattr(user, "voice_reply_mode", None) or "mirror",
        "pending_approvals": resp.pending_approvals or [],
        "model": resp.model,
        "tier": resp.tier,
        "provider": resp.provider,
        "thinking_level": resp.thinking_level,
        "model_pref": resp.model_pref,
        "prompt_tokens": resp.prompt_tokens,
        "completion_tokens": resp.completion_tokens,
        "cost_usd": resp.cost_usd,
        "usage_footer": resp.usage_footer,
        "attachments": resp.attachments or [],
        "tool_trace": getattr(resp, "tool_trace", None) or [],
        "reasoning": getattr(resp, "reasoning", None),
        "suggested_mode": getattr(resp, "suggested_mode", None),
        "suggested_mode_reason": getattr(resp, "suggested_mode_reason", None),
        "voice": False,
    }


@router.post("/api/v1/channels/telegram/photo")
async def telegram_photo(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    """Vision: user sent a photo — OCR + objects via multimodal model."""
    require_bot(x_bot_secret)
    user = await user_by_telegram(session, settings.hub_id, str(body.get("telegram_user_id")))
    import base64

    raw_hex = str(body.get("image_hex") or "")
    try:
        raw = bytes.fromhex(raw_hex) if raw_hex else b""
    except ValueError as exc:
        raise HTTPException(400, "image_hex must be hex") from exc
    if not raw:
        raise HTTPException(400, "empty image")
    mime = str(body.get("mime") or "image/jpeg")
    caption = str(body.get("caption") or body.get("text") or "").strip()
    meta = save_bytes(
        hub_id=settings.hub_id,
        user_id=str(user.id),
        data=raw,
        filename=str(body.get("filename") or "photo.jpg"),
        content_type=mime,
        source="telegram_photo",
    )
    ctx = AuthContext(user=user, hub_id=settings.hub_id, role=user.role)
    op_on = bool(
        user.operator_mode_enabled
        and user.operator_mode_until
        and user.operator_mode_until > datetime.now(UTC)
    )
    mode = "agent" if op_on else (user.default_session_mode or "ask")
    resp = await run_chat(
        ChatRequest(
            message=caption
            or "Распознай текст на фото (OCR) и кратко опиши объекты/сцену.",
            session_mode=mode,
            channel="telegram",
            auto_route=True,
            image_base64=base64.b64encode(raw).decode("ascii"),
            image_mime=mime,
            file_ids=[meta["id"]],
        ),
        ctx=ctx,
        session=session,
        settings=settings,
    )
    out = tg_chat_out(resp, mode=mode, op_on=op_on, user=user)
    out["file_id"] = meta["id"]
    return out


@router.post("/api/v1/channels/telegram/document")
async def telegram_document(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    """User uploaded a file — store + ask model (hub_file_read)."""
    require_bot(x_bot_secret)
    user = await user_by_telegram(session, settings.hub_id, str(body.get("telegram_user_id")))

    raw_hex = str(body.get("file_hex") or "")
    try:
        raw = bytes.fromhex(raw_hex) if raw_hex else b""
    except ValueError as exc:
        raise HTTPException(400, "file_hex must be hex") from exc
    if not raw:
        raise HTTPException(400, "empty file")
    if len(raw) > 12_000_000:
        raise HTTPException(413, "file too large (max 12MB)")
    filename = str(body.get("filename") or "upload.bin")
    mime = str(body.get("mime") or "application/octet-stream")
    caption = str(body.get("caption") or body.get("text") or "").strip()
    stored = save_upload_for_llm(
        hub_id=settings.hub_id,
        user_id=str(user.id),
        data=raw,
        filename=filename,
        content_type=mime,
        source="telegram_document",
    )
    meta = stored["original"]
    md_meta = stored.get("md")
    file_ids = [meta["id"]]
    if md_meta:
        file_ids.append(md_meta["id"])
    ctx = AuthContext(user=user, hub_id=settings.hub_id, role=user.role)
    op_on = bool(
        user.operator_mode_enabled
        and user.operator_mode_until
        and user.operator_mode_until > datetime.now(UTC)
    )
    mode = "agent" if op_on else (user.default_session_mode or "ask")
    conv_note = ""
    if md_meta:
        conv_note = (
            f" Файл сконвертирован в Markdown для модели: "
            f"{md_meta['filename']} (md_file_id={md_meta['id']}, из {stored['convert'].get('format')})."
        )
    elif stored.get("convert") and not stored["convert"].get("ok"):
        conv_note = f" Автоконверт в MD не удался: {stored['convert'].get('note') or 'n/a'}."
    prompt = (
        caption
        or f"Пользователь загрузил файл {filename}.{conv_note} "
        f"Опирайся на Markdown-версию, кратко опиши и спроси что сделать дальше."
    )
    if caption and conv_note:
        prompt = caption + conv_note
    # Images as documents → vision path
    image_b64 = None
    image_mime = None
    if mime.startswith("image/"):
        import base64

        image_b64 = base64.b64encode(raw).decode("ascii")
        image_mime = mime
    resp = await run_chat(
        ChatRequest(
            message=prompt,
            session_mode=mode,
            channel="telegram",
            auto_route=True,
            file_ids=file_ids,
            image_base64=image_b64,
            image_mime=image_mime,
        ),
        ctx=ctx,
        session=session,
        settings=settings,
    )
    out = tg_chat_out(resp, mode=mode, op_on=op_on, user=user)
    out["file_id"] = meta["id"]
    out["md_file_id"] = md_meta["id"] if md_meta else None
    # Also send the markdown twin back so user can keep the OSS-friendly copy
    if md_meta:
        packed = load_bytes(settings.hub_id, str(user.id), md_meta["id"])
        if packed:
            m, data = packed
            atts = list(out.get("attachments") or [])
            atts.insert(
                0,
                {
                    "file_id": m["id"],
                    "filename": m["filename"],
                    "content_type": m["content_type"],
                    "size": m["size"],
                    "hex": data.hex() if len(data) <= 12_000_000 else "",
                    "too_large": len(data) > 12_000_000,
                },
            )
            out["attachments"] = atts
    return out


