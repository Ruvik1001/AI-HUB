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

router = APIRouter(tags=['projects'])

@router.post("/api/v1/projects")
async def create_project(
    body: ProjectCreate,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = ProjectService(session, ctx.hub_id, ctx.user.id)
    if body.mode == "remote":
        if not body.git_url:
            raise HTTPException(400, "git_url required")
        p = await svc.create_remote(body.name, body.git_url)
    elif body.mode == "local":
        if not body.local_alias:
            raise HTTPException(400, "local_alias required")
        p = await svc.create_local(body.name, body.local_alias, body.upload_mode)
    else:
        raise HTTPException(400, "mode must be remote|local")
    await session.commit()
    return {
        "id": str(p.id),
        "name": p.name,
        "mode": p.mode,
        "git_url": p.git_url,
        "local_alias": p.local_alias,
        "meta": p.meta,
    }


@router.post("/api/v1/projects/{project_id}/index")
async def index_project(
    project_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = ProjectService(session, ctx.hub_id, ctx.user.id)
    p = await svc.mark_indexed(project_id)
    if not p:
        raise HTTPException(404, "Remote project not found")
    await session.commit()
    return {"id": str(p.id), "indexed": True}


@router.get("/api/v1/projects")
async def list_projects(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    svc = ProjectService(session, ctx.hub_id, ctx.user.id)
    items = await svc.list()
    return [
        {
            "id": str(p.id),
            "name": p.name,
            "mode": p.mode,
            "git_url": p.git_url,
            "local_alias": p.local_alias,
            "upload_mode": p.upload_mode,
            "meta": p.meta,
        }
        for p in items
    ]

