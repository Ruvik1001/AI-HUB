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

router = APIRouter(tags=['mcp'])

@router.get("/api/v1/mcp/templates")
async def mcp_templates(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    return McpManager(session, ctx.hub_id).catalog_templates()


@router.post("/api/v1/mcp/servers")
async def mcp_register(
    body: McpRegister,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    mgr = McpManager(session, ctx.hub_id)
    s = await mgr.register_server(body.name, body.transport, body.config)
    await session.commit()
    return {"id": str(s.id), "name": s.name}


@router.post("/api/v1/mcp/grants")
async def mcp_grant(
    body: McpGrantIn,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    mgr = McpManager(session, ctx.hub_id)
    g = await mgr.set_grant(
        body.server_id, role=body.role, tool_allow=body.tool_allow, tool_deny=body.tool_deny
    )
    await session.commit()
    return {"id": str(g.id)}


@router.post("/api/v1/mcp/invoke")
async def mcp_invoke(
    body: McpInvokeIn,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    mgr = McpManager(session, ctx.hub_id)
    try:
        result = await mgr.invoke(
            server_id=body.server_id,
            tool=body.tool,
            arguments=body.arguments,
            user_id=ctx.user.id,
            role=ctx.role.value,
        )
    except McpInvokeDenied as exc:
        await session.commit()
        raise HTTPException(403, str(exc)) from exc
    await session.commit()
    return result.output


