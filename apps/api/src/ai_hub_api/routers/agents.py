from __future__ import annotations

import asyncio
import csv
import io
import os
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from ai_hub_agents.catalog import route_agent
from ai_hub_agents.files_store import load_bytes, save_bytes, save_upload_for_llm
from ai_hub_agents.local_jobs import claim_next, complete, device_online, heartbeat
from ai_hub_agents.ssh_tool import execute_tool_call, ssh_allowlist
from ai_hub_api.deps import AuthContext, get_current_user, get_db, require_roles
from ai_hub_api.schemas import (
    BridgeContextPreview,
    ChatRequest,
    ChatResponse,
    ConversationCreate,
    ConversationOut,
    DeviceSessionCreate,
    LoginRequest,
    McpGrantIn,
    McpInvokeIn,
    McpRegister,
    MemoryUpsert,
    OperatorEnable,
    ProfileUpdate,
    ProjectCreate,
    RegisterRequest,
    SecretCardTest,
    TaskCreate,
    TokenResponse,
    UserOut,
)
from ai_hub_api.services.chat import chat as run_chat
from ai_hub_api.services.text_safety import looks_like_ops_request, redact_inline_secrets
from ai_hub_api.state import AGENT_CATALOG, LINK_CODES, SKILL_CATALOG
from ai_hub_channels.continuum import ConversationService
from ai_hub_core.audit import write_audit
from ai_hub_core.auth import create_token, hash_password, verify_password
from ai_hub_core.config import Settings, get_settings
from ai_hub_core.hub_control import HUB_CONTROL
from ai_hub_core.models import Role, UsageRecord, User
from ai_hub_core.tenancy import can_enable_operator_mode
from ai_hub_llm.router import BudgetExceeded, BudgetGuard, UsageLedger, fetch_provider_balances
from ai_hub_mcp_manager.manager import McpInvokeDenied, McpManager
from ai_hub_memory.context import DialogContextService
from ai_hub_memory.service import MemoryService, WorkingProfile
from ai_hub_privacy.redaction import is_path_allowed, preview_context, redact_secrets
from ai_hub_projects.service import ProjectService
from ai_hub_tasks.service import TaskService, TaskStatus
from fastapi import Depends, Header, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import APIRouter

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
    conv = await svc.create(
        title=body.title or "New chat",
        session_mode=body.session_mode,
        agent_id=body.agent_id,
        model_tier=body.model_tier or "cheap",
        channel="web",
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


@router.get("/api/v1/conversations", response_model=list[ConversationOut])
async def list_conversations(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[ConversationOut]:
    svc = ConversationService(session, ctx.hub_id, ctx.user.id)
    items = await svc.list()
    return [
        ConversationOut(
            id=c.id,
            title=c.title,
            session_mode=c.session_mode,
            agent_id=c.agent_id,
            model_tier=c.model_tier,
            channel=c.channel,
            created_at=c.created_at,
        )
        for c in items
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


