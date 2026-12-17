"""One-shot splitter: monolith snapshot → routers/services/factory."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "ai_hub_api"
SRC = (ROOT / "_monolith_snapshot.py").read_text(encoding="utf-8").splitlines(keepends=True)


def sl(a: int, b: int) -> str:
    return "".join(SRC[a - 1 : b])


def to_router(body: str) -> str:
    return body.replace("@app.", "@router.")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print("wrote", path.relative_to(ROOT.parent.parent), "lines", text.count("\n") + 1)


# --- state ---
write(
    ROOT / "state.py",
    '''"""Shared process state (catalogs, ephemeral link codes)."""
from __future__ import annotations

import uuid

from ai_hub_agents.catalog import AgentCatalog
from ai_hub_skills.catalog import SkillCatalog

LINK_CODES: dict[str, uuid.UUID] = {}
AGENT_CATALOG = AgentCatalog()
SKILL_CATALOG = SkillCatalog()
''',
)

write(ROOT / "services" / "__init__.py", '"""Domain services for the API app."""\n')
write(
    ROOT / "services" / "text_safety.py",
    '''"""Shared text heuristics for chat / telegram."""
from __future__ import annotations

from ai_hub_privacy.redaction import redact_secrets


def looks_like_ops_request(text: str) -> bool:
    t = (text or "").lower()
    keys = (
        "ssh",
        "docker",
        "container",
        "контейнер",
        "сервер",
        "server",
        "systemctl",
        "journalctl",
        "kubectl",
        "на сервере",
        "по ssh",
    )
    return any(k in t for k in keys)


def redact_inline_secrets(text: str) -> str:
    return redact_secrets(text or "")
''',
)

# Extract chat function body (def only) into service
chat_fn = sl(351, 763)
chat_fn = chat_fn.replace("_AGENT_CATALOG", "AGENT_CATALOG")
chat_fn = chat_fn.replace("_SKILL_CATALOG", "SKILL_CATALOG")
chat_fn = chat_fn.replace("_looks_like_ops_request", "looks_like_ops_request")
chat_fn = chat_fn.replace("_redact_inline_secrets", "redact_inline_secrets")

write(
    ROOT / "services" / "chat.py",
    '''"""Chat orchestration — continuum, tools, prefs, ledger."""
from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime
from typing import Any

from ai_hub_agents.catalog import route_agent
from ai_hub_agents.doc_tool import DOC_CREATE_SPEC, HUB_FILE_WRITE_SPEC
from ai_hub_agents.files_store import (
    HUB_FILE_READ_SPEC,
    describe_for_prompt,
    load_bytes,
)
from ai_hub_agents.http_tool import HTTP_REQUEST_SPEC
from ai_hub_agents.local_jobs import LOCAL_TOOL_SPECS, device_online
from ai_hub_agents.operator_policy import OPERATOR_SYSTEM_PREFIX
from ai_hub_agents.ssh_tool import SSH_TOOL_SPEC, execute_tool_call, ssh_allowlist
from ai_hub_agents.web_tool import WEB_FETCH_SPEC
from ai_hub_api.deps import AuthContext
from ai_hub_api.schemas import ChatRequest, ChatResponse
from ai_hub_api.services.text_safety import looks_like_ops_request, redact_inline_secrets
from ai_hub_api.state import AGENT_CATALOG, SKILL_CATALOG
from ai_hub_channels.continuum import ConversationService
from ai_hub_core.config import Settings
from ai_hub_core.hub_control import HUB_CONTROL
from ai_hub_llm.prefs import format_usage_footer, resolve_prefs
from ai_hub_llm.router import (
    BudgetExceeded,
    BudgetGuard,
    ModelRouter,
    RequestAborted,
    UsageLedger,
)
from ai_hub_memory.context import DialogContextService
from ai_hub_memory.service import MemoryService
from ai_hub_skills.catalog import SKILLS_APPLY_SPEC, SKILLS_LIST_SPEC
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

'''
    + chat_fn
    + "\n",
)

write(ROOT / "routers" / "__init__.py", '"""HTTP routers — one module per domain boundary."""\n')

# Generic router writer
ROUTER_HEADER = '''from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()

'''


def emit_router(name: str, start: int, end: int, extra_imports: str, tags: str) -> None:
    body = to_router(sl(start, end))
    # Fix catalog / link code refs
    body = body.replace("_AGENT_CATALOG", "AGENT_CATALOG")
    body = body.replace("_SKILL_CATALOG", "SKILL_CATALOG")
    body = body.replace("_LINK_CODES", "LINK_CODES")
    body = body.replace("_looks_like_ops_request", "looks_like_ops_request")
    body = body.replace("_redact_inline_secrets", "redact_inline_secrets")
    body = body.replace("_require_bot", "require_bot")
    body = body.replace("_user_by_telegram", "user_by_telegram")
    body = body.replace("_voice_reply_payload", "voice_reply_payload")
    body = body.replace("_tg_chat_out", "tg_chat_out")
    body = body.replace("_tokens(", "tokens(")
    text = f'''from __future__ import annotations

{extra_imports}
from fastapi import APIRouter

router = APIRouter(tags={tags!r})

{body}
'''
    write(ROOT / "routers" / f"{name}.py", text)


# health — custom (uses settings.hub_id properly)
write(
    ROOT / "routers" / "health.py",
    '''from __future__ import annotations

from typing import Any

from ai_hub_core.config import get_settings
from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, Any]:
    settings = get_settings()
    return {
        "status": "ok",
        "service": "api",
        "version": "0.1.0",
        "hub_id": settings.hub_id,
    }
''',
)

# We'll hand-craft import blocks per router by copying from monolith imports + specifics
# For reliability, emit routers that import *needed* symbols via a shared imports pattern:
# each router file starts with the monolith-like imports filtered later if needed.
# Fastest path: put large shared IMPORTS blob.

COMMON = '''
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
'''


def emit(name: str, start: int, end: int, tags: list[str], preamble: str = "") -> None:
    body = to_router(sl(start, end))
    body = body.replace("_AGENT_CATALOG", "AGENT_CATALOG")
    body = body.replace("_SKILL_CATALOG", "SKILL_CATALOG")
    body = body.replace("_LINK_CODES", "LINK_CODES")
    body = body.replace("_looks_like_ops_request", "looks_like_ops_request")
    body = body.replace("_redact_inline_secrets", "redact_inline_secrets")
    body = body.replace("def _require_bot", "def require_bot")
    body = body.replace("_require_bot(", "require_bot(")
    body = body.replace("async def _user_by_telegram", "async def user_by_telegram")
    body = body.replace("_user_by_telegram(", "user_by_telegram(")
    body = body.replace("def _voice_reply_payload", "def voice_reply_payload")
    body = body.replace("_voice_reply_payload(", "voice_reply_payload(")
    body = body.replace("def _tg_chat_out", "def tg_chat_out")
    body = body.replace("_tg_chat_out(", "tg_chat_out(")
    body = body.replace("def _tokens(", "def tokens(")
    body = body.replace("_tokens(", "tokens(")
    if name == "telegram":
        # endpoint helpers call the chat service, not a local route fn
        body = body.replace("await chat(", "await run_chat(")
    text = f'''from __future__ import annotations
{COMMON}
{preamble}
from fastapi import APIRouter

router = APIRouter(tags={tags!r})

{body}
'''
    write(ROOT / "routers" / f"{name}.py", text)


# auth: 178-251 (includes tokens helper)
emit("auth", 178, 251, ["auth"])

# agents + conversations only (256-348), chat separate
agents_conv = to_router(sl(256, 348))
agents_conv = agents_conv.replace("_AGENT_CATALOG", "AGENT_CATALOG")
write(
    ROOT / "routers" / "agents.py",
    f'''from __future__ import annotations
{COMMON}
from fastapi import APIRouter

router = APIRouter(tags=["agents", "conversations"])

{agents_conv}
''',
)

write(
    ROOT / "routers" / "chat.py",
    f'''from __future__ import annotations

from ai_hub_api.deps import AuthContext, get_current_user, get_db
from ai_hub_api.schemas import ChatRequest, ChatResponse
from ai_hub_api.services.chat import chat as run_chat
from ai_hub_core.config import Settings, get_settings
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["chat"])


@router.post("/api/v1/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChatResponse:
    return await run_chat(body, ctx=ctx, session=session, settings=settings)
''',
)

emit("memory", 769, 854, ["memory", "profile"])
emit("projects", 859, 919, ["projects"])
emit("tasks", 922, 985, ["tasks"])
emit("mcp", 990, 1044, ["mcp"])
emit("operator", 1049, 1088, ["operator"])
emit("usage", 1093, 1170, ["usage"])
emit("secrets", 1175, 1243, ["secrets"])
emit("telegram", 1248, 2141, ["telegram"])
emit("devices", 2146, 2235, ["devices", "bridge"])

# factory
write(
    ROOT / "factory.py",
    '''"""FastAPI application factory."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

from ai_hub_core.auth import hash_password
from ai_hub_core.config import SeedUser, get_settings
from ai_hub_core.db import Base, get_engine, init_db
from ai_hub_core.models import Role, User
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select


'''
    + "".join(SRC[85:151])
    + '''


def create_app() -> FastAPI:
    application = FastAPI(title="AI Hub Factory API", version="0.1.0", lifespan=lifespan)
    settings0 = get_settings()
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings0.cors_origins.split(",") if o.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from ai_hub_api.routers import (
        agents,
        auth,
        chat,
        devices,
        health,
        mcp,
        memory,
        operator,
        projects,
        secrets,
        tasks,
        telegram,
        usage,
    )

    for mod in (
        health,
        auth,
        agents,
        chat,
        memory,
        projects,
        tasks,
        mcp,
        operator,
        usage,
        secrets,
        telegram,
        devices,
    ):
        application.include_router(mod.router)
    return application
''',
)

write(
    ROOT / "main.py",
    '''"""API entrypoint — thin wiring only. Domain lives in routers/ + services/."""
from __future__ import annotations

from ai_hub_api.factory import create_app

app = create_app()


def create_app_alias():
    """Backward-compatible name used by some deploy scripts."""
    return create_app()
''',
)

print("DONE")
