from __future__ import annotations

import uuid

from ai_hub_channels.continuum import ConversationService
from ai_hub_core.audit import write_audit
from ai_hub_memory.context import DialogContextService
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db
from ai_hub_api.schemas import (
    ConversationCreate,
    ConversationOut,
    ConversationUpdate,
    MessageOut,
)
from ai_hub_api.state import AGENT_CATALOG

router = APIRouter(tags=["agents", "conversations"])

@router.get("/api/v1/agents")
async def list_agents() -> list[dict]:
    return [
        {
            "id": a.id,
            "name": a.name,
            "goal": a.goal,
            "model_tier": a.model_tier,
            "category": a.category,
        }
        for a in AGENT_CATALOG.list()
    ]


@router.get("/api/v1/agents/{agent_id}/export")
async def export_agent(agent_id: str) -> Response:
    agent = AGENT_CATALOG.get(agent_id)
    if not agent:
        raise HTTPException(404, "Agent not found")
    return Response(content=agent.export_yaml(), media_type="text/yaml")


@router.post("/api/v1/conversations", response_model=ConversationOut)
async def create_conversation(
    body: ConversationCreate,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ConversationOut:
    svc = ConversationService(session, ctx.hub_id, ctx.user.id)
    channel = (body.channel or "web").strip().lower() or "web"
    if channel not in {"web", "vscode", "telegram", "api"}:
        channel = "web"
    title = (body.title or "New chat").strip()[:120] or "New chat"
    conv = await svc.create(
        title=title,
        session_mode=body.session_mode,
        agent_id=body.agent_id,
        model_tier=body.model_tier or "cheap",
        channel=channel,
        sticky=True,
    )
    await session.commit()
    return ConversationOut(
        id=conv.id,
        title=conv.title,
        session_mode=conv.session_mode,
        agent_id=conv.agent_id,
        model_tier=conv.model_tier,
        channel=conv.channel,
        created_at=conv.created_at,
    )


@router.patch("/api/v1/conversations/{conversation_id}", response_model=ConversationOut)
async def rename_conversation(
    conversation_id: uuid.UUID,
    body: ConversationUpdate,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ConversationOut:
    svc = ConversationService(session, ctx.hub_id, ctx.user.id)
    conv = await svc.get(conversation_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    conv.title = body.title.strip()[:120]
    await session.commit()
    return ConversationOut(
        id=conv.id,
        title=conv.title,
        session_mode=conv.session_mode,
        agent_id=conv.agent_id,
        model_tier=conv.model_tier,
        channel=conv.channel,
        created_at=conv.created_at,
    )


@router.post("/api/v1/conversations/{conversation_id}/activate")
async def activate_conversation(
    conversation_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Set sticky active chat for this user (shared across Web/TG/VS Code)."""
    svc = ConversationService(session, ctx.hub_id, ctx.user.id)
    conv = await svc.get(conversation_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    await svc.set_sticky(conversation_id)
    await session.commit()
    return {"ok": True, "conversation_id": str(conv.id), "title": conv.title}


@router.get("/api/v1/conversations", response_model=list[ConversationOut])
async def list_conversations(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[ConversationOut]:
    svc = ConversationService(session, ctx.hub_id, ctx.user.id)
    items = await svc.list()
    # Re-read sticky from DB (ctx.user may be stale after activate in another request)
    from ai_hub_core.models import User as _User

    urow = await session.execute(select(_User).where(_User.id == ctx.user.id))
    fresh = urow.scalar_one_or_none()
    sticky = str(fresh.active_conversation_id) if fresh and fresh.active_conversation_id else None
    return [
        ConversationOut(
            id=c.id,
            title=c.title,
            session_mode=c.session_mode,
            agent_id=c.agent_id,
            model_tier=c.model_tier,
            channel=c.channel,
            created_at=c.created_at,
            active=sticky == str(c.id),
        )
        for c in items
    ]


@router.get("/api/v1/conversations/{conversation_id}/context")
async def conversation_context(
    conversation_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = ConversationService(session, ctx.hub_id, ctx.user.id)
    conv = await svc.get(conversation_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    stats = await DialogContextService(session, ctx.hub_id, ctx.user.id).context_status(
        conversation_id
    )
    stats["title"] = conv.title
    return stats


@router.get("/api/v1/conversations/{conversation_id}/messages", response_model=list[MessageOut])
async def list_conversation_messages(
    conversation_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    limit: int = 80,
) -> list[MessageOut]:
    svc = ConversationService(session, ctx.hub_id, ctx.user.id)
    conv = await svc.get(conversation_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    rows = await svc.messages_for_ui(conversation_id, limit=min(max(limit, 1), 500))
    return [
        MessageOut(
            id=m.id,
            role=m.role,
            content=m.content or "",
            channel=m.channel or "web",
            created_at=m.created_at,
        )
        for m in rows
    ]


@router.delete("/api/v1/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = ConversationService(session, ctx.hub_id, ctx.user.id)
    conv = await svc.get(conversation_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    title = conv.title
    await DialogContextService(session, ctx.hub_id, ctx.user.id).clear_summary(conversation_id)
    ok = await svc.delete(conversation_id)
    await write_audit(
        session,
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        action="chat.delete",
        details={"conversation_id": str(conversation_id), "title": title},
    )
    await session.commit()
    return {"ok": ok, "deleted_id": str(conversation_id), "title": title}


