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

router = APIRouter(tags=['tasks'])

@router.post("/api/v1/tasks")
async def create_task(
    body: TaskCreate,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    task = await svc.create(
        body.title,
        agent_id=body.agent_id,
        conversation_id=body.conversation_id,
        needs_confirmation=body.needs_confirmation,
    )
    if body.needs_confirmation:
        await svc.set_status(task.id, TaskStatus.WAITING_CONFIRMATION)
    await session.commit()
    return {"id": str(task.id), "status": task.status, "title": task.title}


@router.post("/api/v1/tasks/{task_id}/confirm")
async def confirm_task(
    task_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    task = await svc.confirm(task_id)
    if not task:
        raise HTTPException(400, "Cannot confirm")
    await write_audit(session, hub_id=ctx.hub_id, user_id=ctx.user.id, action="task.confirm", resource=str(task_id))
    await session.commit()
    return {"id": str(task.id), "status": task.status}


@router.post("/api/v1/tasks/{task_id}/resume")
async def resume_task(
    task_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    task = await svc.resume_from_checkpoint(task_id)
    if not task:
        raise HTTPException(404, "Task not found")
    await svc.set_status(
        task_id,
        TaskStatus.COMPLETED,
        result={"notify": ["web", "telegram", "vscode"], "ok": True},
    )
    await session.commit()
    return {"id": str(task.id), "status": "completed", "checkpoint": task.checkpoint}


@router.get("/api/v1/tasks")
async def list_tasks(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    return [
        {"id": str(t.id), "title": t.title, "status": t.status, "checkpoint": t.checkpoint, "result": t.result}
        for t in await svc.list()
    ]


