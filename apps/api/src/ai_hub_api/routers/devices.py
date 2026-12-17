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
from ai_hub_agents.local_jobs import claim_next, complete, device_info, device_online, heartbeat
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

router = APIRouter(tags=['devices', 'bridge'])

@router.post("/api/v1/devices/sessions")
async def create_device_session(
    body: DeviceSessionCreate,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    from hashlib import sha256

    from ai_hub_core.models import DeviceSession

    raw = uuid.uuid4().hex + uuid.uuid4().hex
    ds = DeviceSession(
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        device_name=body.device_name,
        token_hash=sha256(raw.encode()).hexdigest(),
    )
    session.add(ds)
    await write_audit(
        session,
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        action="device.session.create",
        details={"device": body.device_name},
    )
    await session.commit()
    return {"session_id": str(ds.id), "device_token": raw}


@router.post("/api/v1/devices/jobs/poll")
async def devices_jobs_poll(
    body: dict | None = None,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    """VS Code extension long-polls this to receive local_* tool jobs."""
    meta = None
    if isinstance(body, dict):
        raw = body.get("device")
        meta = raw if isinstance(raw, dict) else None
    heartbeat(str(ctx.user.id), meta=meta)
    job = claim_next(str(ctx.user.id))
    if not job:
        return {"job": None, "online": True, "device": device_info(str(ctx.user.id))}
    return {
        "job": {
            "id": job.id,
            "tool": job.tool,
            "args": job.args,
        },
        "online": True,
        "device": device_info(str(ctx.user.id)),
    }


@router.post("/api/v1/devices/jobs/{job_id}/result")
async def devices_jobs_result(
    job_id: str,
    body: dict,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    heartbeat(str(ctx.user.id))
    ok = bool(body.get("ok", True))
    result = body.get("result") if isinstance(body.get("result"), dict) else body
    job = complete(job_id, result if isinstance(result, dict) else {"ok": ok, "raw": result}, ok=ok)
    if not job or job.user_id != str(ctx.user.id):
        raise HTTPException(404, "job not found")
    return {"ok": True, "job_id": job_id, "status": job.status}


@router.get("/api/v1/devices/status")
async def devices_status(ctx: AuthContext = Depends(get_current_user)) -> dict:
    uid = str(ctx.user.id)
    return {
        "online": device_online(uid),
        "user_id": uid,
        "device": device_info(uid),
    }


@router.post("/api/v1/bridge/preview")
async def bridge_preview(
    body: BridgeContextPreview,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    safe_snips = []
    for s in body.snippets:
        path = s.get("path", "")
        if body.allow_roots and not is_path_allowed(path, body.allow_roots):
            continue
        safe_snips.append({"path": path, "content": redact_secrets(s.get("content", ""))})
    preview = preview_context(safe_snips)
    await write_audit(
        session,
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        action="ide.context.preview",
        details={"total_chars": preview["total_chars"], "paths": [x["path"] for x in preview["snippets"]]},
    )
    await session.commit()
    return preview

