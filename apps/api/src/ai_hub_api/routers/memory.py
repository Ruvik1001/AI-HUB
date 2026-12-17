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
from ai_hub_memory.service import MemoryService, WorkingProfile
from ai_hub_privacy.redaction import is_path_allowed, preview_context, redact_secrets
from ai_hub_projects.service import ProjectService
from ai_hub_tasks.service import TaskService, TaskStatus
from fastapi import Depends, Header, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


from fastapi import APIRouter

router = APIRouter(tags=['memory', 'profile'])

@router.post("/api/v1/memory")
async def memory_upsert(
    body: MemoryUpsert,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    item = await svc.upsert(scope=body.scope, content=body.content, key=body.key, project_id=body.project_id)
    await session.commit()
    return {"id": str(item.id), "scope": item.scope, "key": item.key}


@router.get("/api/v1/memory/search")
async def memory_search(
    q: str = Query(...),
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    items = await svc.search(q)
    return [{"id": str(i.id), "scope": i.scope, "key": i.key, "content": i.content} for i in items]


@router.delete("/api/v1/memory/{item_id}")
async def memory_forget(
    item_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    ok = await svc.forget(item_id)
    await session.commit()
    if not ok:
        raise HTTPException(404, "Not found")
    return {"forgotten": True}


@router.get("/api/v1/profile")
async def get_profile(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    profile = await svc.get_profile()
    return profile.__dict__


@router.put("/api/v1/profile")
async def put_profile(
    body: ProfileUpdate,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    profile = await svc.get_profile()
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(profile, k, v)
    await svc.save_profile(profile)
    if body.default_session_mode:
        ctx.user.default_session_mode = body.default_session_mode
    await session.commit()
    return profile.__dict__


@router.get("/api/v1/profile/export")
async def export_profile(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Response:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    profile = await svc.get_profile()
    return Response(content=profile.to_yaml(), media_type="text/yaml")


@router.post("/api/v1/profile/import")
async def import_profile(
    raw: str,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    profile = WorkingProfile.from_yaml(raw)
    await svc.save_profile(profile)
    await session.commit()
    return profile.__dict__


