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

router = APIRouter(tags=['secrets'])

@router.get("/api/v1/secrets/cards")
async def secrets_cards(ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN))) -> list[dict]:
    _ = ctx
    return [
        {
            "id": "openrouter",
            "title": "OpenRouter API key",
            "why": "Single key for many models (recommended).",
            "steps": [
                "Open https://openrouter.ai/keys",
                "Create a key",
                "Paste into Hub secrets",
                "Test connection",
            ],
            "scopes": "default",
            "env_key": "OPENROUTER_API_KEY",
        },
        {
            "id": "github",
            "title": "GitHub PAT",
            "why": "Remote project clone / PR ops.",
            "steps": [
                "GitHub → Settings → Developer settings → Tokens",
                "Fine-grained or classic with repo scope",
                "Paste into Hub",
                "Test: GET /user",
            ],
            "scopes": "repo, read:org (minimum)",
            "env_key": "GITHUB_TOKEN",
        },
        {
            "id": "telegram",
            "title": "Telegram bot token",
            "why": "Continue chats in Telegram.",
            "steps": ["Talk to @BotFather", "/newbot", "Copy token", "Paste + Test getMe"],
            "scopes": "bot",
            "env_key": "TELEGRAM_BOT_TOKEN",
        },
        {
            "id": "ssh",
            "title": "SSH host access",
            "why": "Deploy / Ansible targets.",
            "steps": [
                "Generate or paste pubkey",
                "Install on host authorized_keys",
                "Test: ssh echo ok",
            ],
            "scopes": "shell on allowlisted hosts",
            "env_key": "SSH_PRIVATE_KEY",
        },
    ]


@router.post("/api/v1/secrets/test")
async def secrets_test(
    body: SecretCardTest,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
) -> dict:
    _ = ctx
    # Never echo secret; return last4 + stub connectivity
    last4 = body.value[-4:] if len(body.value) >= 4 else "****"
    ok = len(body.value) >= 8
    return {
        "provider": body.provider,
        "ok": ok,
        "last4": last4,
        "message": "Connection stub OK" if ok else "Value too short",
    }


