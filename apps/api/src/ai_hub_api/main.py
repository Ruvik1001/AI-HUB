from __future__ import annotations

import csv
import io
import os
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from ai_hub_agents.catalog import AgentCatalog, route_agent
from ai_hub_agents.operator_policy import OPERATOR_SYSTEM_PREFIX
from ai_hub_agents.ssh_tool import SSH_TOOL_SPEC, execute_tool_call, ssh_allowlist
from ai_hub_channels.continuum import ConversationService
from ai_hub_core.audit import write_audit
from ai_hub_core.auth import create_token, hash_password, verify_password
from ai_hub_core.config import HubMode, SeedUser, Settings, get_settings
from ai_hub_core.db import Base, get_engine, init_db
from ai_hub_core.models import Role, UsageRecord, User
from ai_hub_core.tenancy import can_enable_operator_mode
from ai_hub_llm.router import (
    BudgetExceeded,
    BudgetGuard,
    ModelRouter,
    UsageLedger,
    fetch_provider_balances,
)
from ai_hub_mcp_manager.manager import McpInvokeDenied, McpManager
from ai_hub_memory.service import MemoryService, WorkingProfile
from ai_hub_privacy.redaction import is_path_allowed, preview_context, redact_secrets
from ai_hub_projects.service import ProjectService
from ai_hub_skills.catalog import SkillCatalog
from ai_hub_tasks.service import TaskService, TaskStatus
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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

# In-memory telegram link codes (dev); production uses Redis
_LINK_CODES: dict[str, uuid.UUID] = {}
_AGENT_CATALOG = AgentCatalog()
_SKILL_CATALOG = SkillCatalog()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    try:
        engine = get_engine()
    except RuntimeError:
        init_db(settings)
        engine = get_engine()
    # Create tables for compose/dev (Alembic also available)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # Seed users from hub.yaml (owner + optional teammates)
    hub = settings.load_hub_config()
    from ai_hub_core.db import _session_factory

    assert _session_factory
    async with _session_factory() as session:
        seeds = list(hub.seed_users)
        if hub.seed_owner_email and not any(s.email == hub.seed_owner_email for s in seeds):
            seeds.insert(
                0,
                SeedUser(
                    email=hub.seed_owner_email,
                    password_env="SEED_OWNER_PASSWORD",
                    role="owner",
                    display_name="Owner",
                ),
            )
        for seed in seeds:
            existing = await session.execute(
                select(User).where(User.hub_id == hub.hub_id, User.email == seed.email)
            )
            if existing.scalar_one_or_none() is not None:
                continue
            pwd = os.getenv(seed.password_env) or os.getenv("SEED_OWNER_PASSWORD", "changeme123")
            try:
                role = Role(seed.role)
            except ValueError:
                role = Role.MEMBER
            session.add(
                User(
                    hub_id=hub.hub_id,
                    email=seed.email,
                    password_hash=hash_password(pwd),
                    display_name=seed.display_name or seed.email.split("@")[0],
                    role=role,
                )
            )
        await session.commit()
    yield


app = FastAPI(title="AI Hub Factory API", version="0.1.0", lifespan=lifespan)
settings0 = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings0.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "api",
        "version": "0.1.0",
        "hub_id": get_settings().hub_id,
    }


# ---------- Auth ----------


@app.post("/api/v1/auth/register", response_model=TokenResponse)
async def register(
    body: RegisterRequest,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    hub = settings.load_hub_config()
    if hub.mode == HubMode.DEDICATED:
        count = await session.execute(select(User).where(User.hub_id == settings.hub_id))
        if count.scalars().first() is not None:
            raise HTTPException(400, "Dedicated hub already has an owner; ask for invite")
        role = Role.OWNER
    else:
        role = Role.MEMBER
    exists = await session.execute(
        select(User).where(User.hub_id == settings.hub_id, User.email == body.email)
    )
    if exists.scalar_one_or_none():
        raise HTTPException(400, "Email already registered")
    user = User(
        hub_id=settings.hub_id,
        email=body.email,
        password_hash=hash_password(body.password),
        display_name=body.display_name or body.email.split("@")[0],
        role=role,
    )
    session.add(user)
    await write_audit(session, hub_id=settings.hub_id, action="auth.register", details={"email": body.email})
    await session.commit()
    return _tokens(settings, user)


@app.post("/api/v1/auth/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    result = await session.execute(
        select(User).where(User.hub_id == settings.hub_id, User.email == body.email)
    )
    user = result.scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid credentials")
    await write_audit(session, hub_id=settings.hub_id, user_id=user.id, action="auth.login")
    await session.commit()
    return _tokens(settings, user)


@app.get("/api/v1/me", response_model=UserOut)
async def me(ctx: AuthContext = Depends(get_current_user)) -> UserOut:
    u = ctx.user
    return UserOut(
        id=u.id,
        email=u.email,
        display_name=u.display_name,
        role=u.role.value,
        default_session_mode=u.default_session_mode,
        operator_mode_enabled=bool(u.operator_mode_enabled),
    )


def _tokens(settings: Settings, user: User) -> TokenResponse:
    return TokenResponse(
        access_token=create_token(
            settings, subject=str(user.id), hub_id=user.hub_id, role=user.role, token_type="access"
        ),
        refresh_token=create_token(
            settings, subject=str(user.id), hub_id=user.hub_id, role=user.role, token_type="refresh"
        ),
        hub_id=user.hub_id,
        role=user.role.value,
    )


# ---------- Chat / Agents ----------


@app.get("/api/v1/agents")
async def list_agents() -> list[dict]:
    return [
        {
            "id": a.id,
            "name": a.name,
            "goal": a.goal,
            "model_tier": a.model_tier,
            "category": a.category,
        }
        for a in _AGENT_CATALOG.list()
    ]


@app.get("/api/v1/agents/{agent_id}/export")
async def export_agent(agent_id: str) -> Response:
    agent = _AGENT_CATALOG.get(agent_id)
    if not agent:
        raise HTTPException(404, "Agent not found")
    return Response(content=agent.export_yaml(), media_type="text/yaml")


@app.post("/api/v1/conversations", response_model=ConversationOut)
async def create_conversation(
    body: ConversationCreate,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ConversationOut:
    svc = ConversationService(session, ctx.hub_id, ctx.user.id)
    conv = await svc.create(
        title=body.title,
        session_mode=body.session_mode,
        agent_id=body.agent_id,
        model_tier=body.model_tier or "cheap",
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


@app.get("/api/v1/conversations", response_model=list[ConversationOut])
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


@app.post("/api/v1/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChatResponse:
    hub = settings.load_hub_config()
    ledger = UsageLedger(session, ctx.hub_id)
    guard = BudgetGuard(ledger, hub.budgets)
    try:
        await guard.check(ctx.user.id)
    except BudgetExceeded as exc:
        raise HTTPException(402, str(exc)) from exc

    conv_svc = ConversationService(session, ctx.hub_id, ctx.user.id)
    if body.conversation_id:
        conv = await conv_svc.get(body.conversation_id)
        if not conv:
            raise HTTPException(404, "Conversation not found")
    else:
        conv = await conv_svc.create(
            session_mode=body.session_mode or ctx.user.default_session_mode,
            agent_id=body.agent_id,
            channel=body.channel,
        )

    mode = body.session_mode or conv.session_mode
    conv.session_mode = mode
    agent_id = body.agent_id or conv.agent_id
    if body.auto_route and not agent_id:
        agent_id = route_agent(body.message, _AGENT_CATALOG).id
    conv.agent_id = agent_id
    agent = _AGENT_CATALOG.get(agent_id) if agent_id else None

    mem = MemoryService(session, ctx.hub_id, ctx.user.id)
    profile_block = await mem.profile_prompt()
    skill_block = _SKILL_CATALOG.bind(agent.skills if agent else ["cost_aware"])
    operator_on = False
    operator_block = ""
    if ctx.user.operator_mode_enabled:
        if ctx.user.operator_mode_until and ctx.user.operator_mode_until > datetime.now(UTC):
            operator_on = True
            hosts = ", ".join(sorted(ssh_allowlist()))
            operator_block = (
                f"{OPERATOR_SYSTEM_PREFIX}\nAllowlisted SSH hosts: {hosts}\n"
                "If the user asks about containers/servers, call ssh_run "
                "(e.g. command='docker ps --format \"table {{{{.Names}}}}\\t{{{{.Status}}}}\\t{{{{.Ports}}}}\"')."
            )
        else:
            ctx.user.operator_mode_enabled = False

    system_extra = "\n\n".join(
        x for x in [profile_block, skill_block, agent.system_prompt if agent else "", operator_block] if x
    )

    # Mode tool policy note
    if mode == "ask" and not operator_on:
        system_extra += "\n\nMODE=Ask: read-only, no code edits."
    elif mode == "plan":
        system_extra += "\n\nMODE=Plan: research and plan only; do not apply changes."
    elif mode == "debug":
        system_extra += "\n\nMODE=Debug: hypothesize → reproduce → minimal fix → verify."

    if not operator_on and _looks_like_ops_request(body.message):
        system_extra += (
            "\n\nThe user asked for remote server/docker actions, but Operator Mode is OFF. "
            "Tell them (in Russian) to enable Operator Mode in Web (sidebar) first, "
            "then repeat the request. Do not invent SSH results."
        )

    safe_user_text = _redact_inline_secrets(body.message)
    await conv_svc.add_message(conv.id, role="user", content=safe_user_text, channel=body.channel)

    router = ModelRouter(settings, mock=os.getenv("LLM_MOCK", "0") == "1")
    tier = body.model_tier or (agent.model_tier if agent else None) or conv.model_tier
    if operator_on and tier in (None, "nano", "cheap"):
        tier = "standard"
    result = await router.chat(
        messages=[{"role": "user", "content": safe_user_text}],
        session_mode=mode if not operator_on else "agent",
        tier=tier,
        boost=body.boost or operator_on,
        system_extra=system_extra,
        tools=[SSH_TOOL_SPEC] if operator_on else None,
        tool_executor=execute_tool_call if operator_on else None,
    )
    conv.model_tier = result.tier.value
    await conv_svc.add_message(
        conv.id,
        role="assistant",
        content=result.content,
        channel=body.channel,
        meta={"model": result.model, "tier": result.tier.value, "agent_id": agent_id},
    )
    await ledger.record(
        user_id=ctx.user.id,
        model=result.model,
        tier=result.tier.value,
        session_mode=mode,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        cost_usd=result.cost_usd,
        conversation_id=conv.id,
        agent_id=agent_id,
    )
    await session.commit()
    return ChatResponse(
        conversation_id=conv.id,
        reply=result.content,
        agent_id=agent_id,
        session_mode=mode,
        model=result.model,
        tier=result.tier.value,
        cost_usd=result.cost_usd,
        mocked=result.mocked,
    )


# ---------- Memory / Profile ----------


@app.post("/api/v1/memory")
async def memory_upsert(
    body: MemoryUpsert,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    item = await svc.upsert(scope=body.scope, content=body.content, key=body.key, project_id=body.project_id)
    await session.commit()
    return {"id": str(item.id), "scope": item.scope, "key": item.key}


@app.get("/api/v1/memory/search")
async def memory_search(
    q: str = Query(...),
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    items = await svc.search(q)
    return [{"id": str(i.id), "scope": i.scope, "key": i.key, "content": i.content} for i in items]


@app.delete("/api/v1/memory/{item_id}")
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


@app.get("/api/v1/profile")
async def get_profile(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    profile = await svc.get_profile()
    return profile.__dict__


@app.put("/api/v1/profile")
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


@app.get("/api/v1/profile/export")
async def export_profile(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Response:
    svc = MemoryService(session, ctx.hub_id, ctx.user.id)
    profile = await svc.get_profile()
    return Response(content=profile.to_yaml(), media_type="text/yaml")


@app.post("/api/v1/profile/import")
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


# ---------- Projects / Tasks ----------


@app.post("/api/v1/projects")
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


@app.post("/api/v1/projects/{project_id}/index")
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


@app.get("/api/v1/projects")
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


@app.post("/api/v1/tasks")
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


@app.post("/api/v1/tasks/{task_id}/confirm")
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


@app.post("/api/v1/tasks/{task_id}/resume")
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


@app.get("/api/v1/tasks")
async def list_tasks(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    svc = TaskService(session, ctx.hub_id, ctx.user.id)
    return [
        {"id": str(t.id), "title": t.title, "status": t.status, "checkpoint": t.checkpoint, "result": t.result}
        for t in await svc.list()
    ]


# ---------- MCP ----------


@app.get("/api/v1/mcp/templates")
async def mcp_templates(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    return McpManager(session, ctx.hub_id).catalog_templates()


@app.post("/api/v1/mcp/servers")
async def mcp_register(
    body: McpRegister,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    mgr = McpManager(session, ctx.hub_id)
    s = await mgr.register_server(body.name, body.transport, body.config)
    await session.commit()
    return {"id": str(s.id), "name": s.name}


@app.post("/api/v1/mcp/grants")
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


@app.post("/api/v1/mcp/invoke")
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


# ---------- Operator Mode ----------


@app.post("/api/v1/operator/enable")
async def operator_enable(
    body: OperatorEnable,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    hub = settings.load_hub_config()
    if not can_enable_operator_mode(
        role=ctx.role.value,
        hub_mode=hub.mode,
        allowed_roles=hub.operator_roles,
    ):
        raise HTTPException(403, f"Operator Mode not allowed for role={ctx.role.value}")
    if not verify_password(body.password, ctx.user.password_hash):
        raise HTTPException(401, "Re-auth failed")
    ctx.user.operator_mode_enabled = True
    ctx.user.operator_mode_until = datetime.now(UTC) + timedelta(minutes=body.ttl_minutes)
    await write_audit(
        session,
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        action="operator.enable",
        details={"ttl_minutes": body.ttl_minutes},
    )
    await session.commit()
    return {"enabled": True, "until": ctx.user.operator_mode_until.isoformat()}


@app.post("/api/v1/operator/disable")
async def operator_disable(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    ctx.user.operator_mode_enabled = False
    ctx.user.operator_mode_until = None
    await write_audit(session, hub_id=ctx.hub_id, user_id=ctx.user.id, action="operator.disable")
    await session.commit()
    return {"enabled": False}


# ---------- Usage export ----------


@app.get("/api/v1/usage/summary")
async def usage_summary(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    hub = settings.load_hub_config()
    guard = BudgetGuard(UsageLedger(session, ctx.hub_id), hub.budgets)
    return await guard.usage_summary(ctx.user.id)


@app.get("/api/v1/providers/balances")
async def providers_balances(
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict:
    """RouterAI credits + QCode status. Auth: JWT Bearer or bot secret."""
    expected = os.getenv("INTERNAL_BOT_SECRET", "dev-bot-secret")
    ok = x_bot_secret == expected
    if not ok and authorization and authorization.lower().startswith("bearer "):
        from ai_hub_core.auth import decode_token

        try:
            decode_token(settings, authorization.split(" ", 1)[1])
            ok = True
        except ValueError:
            ok = False
    if not ok:
        raise HTTPException(401, "Not authenticated")
    return await fetch_provider_balances(settings)


@app.get("/api/v1/usage/export")
async def usage_export(
    fmt: str = Query("json", pattern="^(json|csv)$"),
    days: int = Query(30, ge=1, le=365),
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    since = datetime.now(UTC) - timedelta(days=days)
    q = select(UsageRecord).where(
        UsageRecord.hub_id == ctx.hub_id,
        UsageRecord.created_at >= since,
    )
    # Members only see own usage; owner/admin see hub
    if ctx.role in (Role.MEMBER, Role.VIEWER):
        q = q.where(UsageRecord.user_id == ctx.user.id)
    result = await session.execute(q.order_by(UsageRecord.created_at.desc()))
    rows = list(result.scalars().all())
    payload = [
        {
            "id": str(r.id),
            "user_id": str(r.user_id),
            "model": r.model,
            "tier": r.tier,
            "session_mode": r.session_mode,
            "agent_id": r.agent_id,
            "prompt_tokens": r.prompt_tokens,
            "completion_tokens": r.completion_tokens,
            "cost_usd": r.cost_usd,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
    if fmt == "json":
        return payload
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(payload[0].keys()) if payload else ["id"])
    writer.writeheader()
    for row in payload:
        writer.writerow(row)
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=usage.csv"},
    )


# ---------- Secrets wizard ----------


@app.get("/api/v1/secrets/cards")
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


@app.post("/api/v1/secrets/test")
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


# ---------- Telegram channel continuum ----------


@app.post("/api/v1/channels/telegram/link-code")
async def telegram_link_code(
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    code = uuid.uuid4().hex[:8]
    _LINK_CODES[code] = ctx.user.id
    return {"code": code, "expires_hint": "15m"}


def _require_bot(secret: str | None) -> None:
    expected = os.getenv("INTERNAL_BOT_SECRET", "dev-bot-secret")
    if secret != expected:
        raise HTTPException(401, "Invalid bot secret")


def _looks_like_ops_request(text: str) -> bool:
    t = (text or "").lower()
    keys = (
        "ssh",
        "docker",
        "контейнер",
        "сервер",
        "сервак",
        "root@",
        "systemctl",
        "подключ",
        "hostname",
        "kubectl",
    )
    return any(k in t for k in keys)


def _redact_inline_secrets(text: str) -> str:
    """Strip pasted passwords/keys from chat before LLM/storage."""
    import re

    out = text or ""
    out = re.sub(r"(?i)(password|пароль|passwd)\s*[:=]\s*\S+", r"\1: ***", out)
    out = re.sub(r"(?i)(root@[^\s]+)\s+\S+", r"\1 ***", out)
    out = re.sub(r"(?i)(BEGIN [A-Z ]*PRIVATE KEY[\s\S]*?END [A-Z ]*PRIVATE KEY)", "***KEY***", out)
    return out


@app.post("/api/v1/channels/telegram/link")
async def telegram_link(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    _require_bot(x_bot_secret)
    code = body.get("code")
    tg_id = body.get("telegram_user_id")
    user_id = _LINK_CODES.pop(code, None)
    if not user_id:
        raise HTTPException(400, "Invalid code")
    result = await session.execute(select(User).where(User.id == user_id, User.hub_id == settings.hub_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(404, "User not found")
    user.telegram_user_id = str(tg_id)
    await session.commit()
    return {"email": user.email}


async def _user_by_telegram(session: AsyncSession, hub_id: str, tg_id: str) -> User:
    result = await session.execute(
        select(User).where(User.hub_id == hub_id, User.telegram_user_id == tg_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(404, "Telegram not linked")
    return user


@app.post("/api/v1/channels/telegram/control")
async def telegram_control(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    """Telegram /mode /operator /whoami without JWT (bot secret + tg user id)."""
    _require_bot(x_bot_secret)
    user = await _user_by_telegram(session, settings.hub_id, str(body.get("telegram_user_id")))
    action = str(body.get("action") or "").lower()
    hub = settings.load_hub_config()

    if action == "whoami":
        return {
            "email": user.email,
            "role": user.role.value,
            "mode": user.default_session_mode,
            "operator": bool(
                user.operator_mode_enabled
                and user.operator_mode_until
                and user.operator_mode_until > datetime.now(UTC)
            ),
            "operator_until": user.operator_mode_until.isoformat() if user.operator_mode_until else None,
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


@app.post("/api/v1/channels/telegram/message")
async def telegram_message(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    """Telegram continuum — same Operator/tools path as Web chat."""
    _require_bot(x_bot_secret)
    user = await _user_by_telegram(session, settings.hub_id, str(body.get("telegram_user_id")))
    text = str(body.get("text") or "")
    from ai_hub_api.schemas import ChatRequest

    ctx = AuthContext(user=user, hub_id=settings.hub_id, role=user.role)
    op_on = bool(
        user.operator_mode_enabled
        and user.operator_mode_until
        and user.operator_mode_until > datetime.now(UTC)
    )
    mode = "agent" if op_on else (user.default_session_mode or "ask")
    resp = await chat(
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
    return {"reply": resp.reply, "conversation_id": str(resp.conversation_id), "mode": mode, "operator": op_on}


@app.post("/api/v1/channels/telegram/voice")
async def telegram_voice(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    _require_bot(x_bot_secret)
    user = await _user_by_telegram(session, settings.hub_id, str(body.get("telegram_user_id")))
    # Stub STT: hex audio → placeholder transcript
    transcript = f"[stt] voice message ({body.get('duration', 0)}s)"
    conv_svc = ConversationService(session, settings.hub_id, user.id)
    conv = await conv_svc.active_for_user() or await conv_svc.create(channel="telegram")
    await conv_svc.add_message(
        conv.id,
        role="user",
        content=transcript,
        channel="telegram",
        meta={"voice": True},
    )
    router = ModelRouter(settings, mock=os.getenv("LLM_MOCK", "0") == "1")
    result = await router.chat(messages=[{"role": "user", "content": transcript}], session_mode=conv.session_mode)
    await conv_svc.add_message(conv.id, role="assistant", content=result.content, channel="telegram")
    await session.commit()
    return {"transcript": transcript, "reply": result.content, "conversation_id": str(conv.id)}


# ---------- VS Code device session / bridge ----------


@app.post("/api/v1/devices/sessions")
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


@app.post("/api/v1/bridge/preview")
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


def create_app() -> FastAPI:
    return app
