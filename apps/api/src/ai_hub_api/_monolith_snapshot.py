from __future__ import annotations

import asyncio
import csv
import io
import os
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from ai_hub_agents.catalog import AgentCatalog, route_agent
from ai_hub_agents.doc_tool import DOC_CREATE_SPEC, HUB_FILE_WRITE_SPEC
from ai_hub_agents.files_store import (
    HUB_FILE_READ_SPEC,
    describe_for_prompt,
    load_bytes,
    save_bytes,
    save_upload_for_llm,
)
from ai_hub_agents.http_tool import HTTP_REQUEST_SPEC
from ai_hub_agents.local_jobs import (
    LOCAL_TOOL_SPECS,
    claim_next,
    complete,
    device_online,
    heartbeat,
)
from ai_hub_agents.operator_policy import OPERATOR_SYSTEM_PREFIX
from ai_hub_agents.ssh_tool import SSH_TOOL_SPECS, execute_tool_call, ssh_allowlist
from ai_hub_agents.web_tool import WEB_FETCH_SPEC
from ai_hub_channels.continuum import ConversationService
from ai_hub_core.audit import write_audit
from ai_hub_core.auth import create_token, hash_password, verify_password
from ai_hub_core.config import HubMode, SeedUser, Settings, get_settings
from ai_hub_core.db import Base, get_engine, init_db
from ai_hub_core.hub_control import HUB_CONTROL
from ai_hub_core.models import Role, UsageRecord, User
from ai_hub_core.tenancy import can_enable_operator_mode
from ai_hub_llm.prefs import format_usage_footer, resolve_prefs
from ai_hub_llm.router import (
    BudgetExceeded,
    BudgetGuard,
    ModelRouter,
    RequestAborted,
    UsageLedger,
    fetch_provider_balances,
)
from ai_hub_mcp_manager.manager import McpInvokeDenied, McpManager
from ai_hub_memory.context import DialogContextService
from ai_hub_memory.service import MemoryService, WorkingProfile
from ai_hub_privacy.redaction import is_path_allowed, preview_context, redact_secrets
from ai_hub_projects.service import ProjectService
from ai_hub_skills.catalog import SKILLS_APPLY_SPEC, SKILLS_LIST_SPEC, SkillCatalog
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

        def _patch_schema(sync_conn) -> None:
            # Additive columns for existing prod DBs (create_all does not ALTER).
            sync_conn.exec_driver_sql(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS voice_reply_mode VARCHAR(16) DEFAULT 'mirror'"
            )
            sync_conn.exec_driver_sql(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS active_conversation_id UUID"
            )
            sync_conn.exec_driver_sql(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS preferred_model_tier VARCHAR(16) DEFAULT 'auto'"
            )
            sync_conn.exec_driver_sql(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS thinking_level VARCHAR(16) DEFAULT 'auto'"
            )

        await conn.run_sync(_patch_schema)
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


@app.delete("/api/v1/conversations/{conversation_id}")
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


@app.post("/api/v1/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChatResponse:
    hub = settings.load_hub_config()
    if HUB_CONTROL.is_locked():
        lock = HUB_CONTROL.lockdown_status()
        raise HTTPException(
            423,
            f"Hub LOCKED by {lock.get('by_email') or lock.get('by_user_id')}. "
            f"Reason: {lock.get('reason') or '—'}. Owner: /unlock in Telegram.",
        )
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
        # Continuum: sticky thread / richest history (TG/Web without id).
        conv = await conv_svc.continuum_for_user()
        if not conv:
            conv = await conv_svc.create(
                session_mode=body.session_mode or ctx.user.default_session_mode,
                agent_id=body.agent_id,
                channel=body.channel,
                sticky=True,
            )
        else:
            await conv_svc.set_sticky(conv.id)

    mode = body.session_mode or conv.session_mode
    conv.session_mode = mode
    # Explicit agent sticks; otherwise re-route each turn (don't keep security_auditor forever)
    explicit_agent = bool(body.agent_id)
    if body.agent_id:
        agent_id = body.agent_id
    elif body.auto_route:
        agent_id = route_agent(body.message, _AGENT_CATALOG).id
    else:
        agent_id = conv.agent_id
    conv.agent_id = agent_id
    agent = _AGENT_CATALOG.get(agent_id) if agent_id else None

    mem = MemoryService(session, ctx.hub_id, ctx.user.id)
    profile_block = await mem.profile_prompt()
    base_skills = list(agent.skills if agent else ["cost_aware"])
    auto_skills = _SKILL_CATALOG.suggest(body.message or "")
    for sid in auto_skills:
        if sid not in base_skills:
            base_skills.append(sid)
    skill_block = _SKILL_CATALOG.bind(base_skills)
    if auto_skills:
        skill_block += (
            "\n\nAuto-selected skills for this request: "
            + ", ".join(auto_skills)
            + ". Follow them. You may call skills_list / skills_apply for more."
        )
    operator_on = False
    operator_block = ""
    if ctx.user.operator_mode_enabled:
        if ctx.user.operator_mode_until and ctx.user.operator_mode_until > datetime.now(UTC):
            operator_on = True
            hosts = ", ".join(sorted(ssh_allowlist()))
            operator_block = (
                f"{OPERATOR_SYSTEM_PREFIX}\nAllowlisted SSH hosts: {hosts}\n"
                "If the user asks about load/servers/containers, call structured SSH tools "
                "(ssh_uptime/ssh_free/ssh_df/ssh_docker_ps); do not use ssh_run for routine inspect. "
                "Legacy note (ignore unless freeform enabled): call ssh_run "
                "(e.g. command='docker ps --format \"table {{{{.Names}}}}\\t{{{{.Status}}}}\\t{{{{.Ports}}}}\"')."
            )
        else:
            ctx.user.operator_mode_enabled = False

    system_extra = "\n\n".join(
        x for x in [profile_block, skill_block, agent.system_prompt if agent else "", operator_block] if x
    )

    # Mode tool policy note
    if mode == "ask" and not operator_on:
        system_extra += "\n\nMODE=Ask: read-only, no code edits. You MAY use web_fetch for public URLs."
    elif mode == "plan":
        system_extra += "\n\nMODE=Plan: research and plan only; do not apply changes. Use web_fetch when facts from the web are needed."
    elif mode == "debug":
        system_extra += "\n\nMODE=Debug: hypothesize → reproduce → minimal fix → verify."

    system_extra += (
        "\n\nTOOLS — use them, never invent results:\n"
        "- doc_create: make md/docx/pptx/csv/html for the user (презы, ТЗ, отчёты) — ALWAYS attach a file\n"
        "- hub_file_write / hub_file_read: iterative edits of Hub files by file_id\n"
        "- skills_list / skills_apply: propose & load playbooks when useful\n"
        "- web_fetch / http_request: internet & APIs\n"
        "- local_*: PC via VS Code bridge when online\n"
        "- ssh_run: Operator Mode only\n"
        "For presentations/docs: call doc_create, don't only paste the whole deck in chat. "
        "On revisions: regenerate/update the file. "
        "For images: OCR + objects from attached image content."
    )

    if not operator_on and _looks_like_ops_request(body.message):
        system_extra += (
            "\n\nThe user asked for remote server/docker actions, but Operator Mode is OFF. "
            "Tell them (in Russian) to enable Operator Mode in Web (sidebar) first, "
            "then repeat the request. Do not invent SSH results."
        )

    safe_user_text = _redact_inline_secrets(body.message or "")
    file_notes: list[str] = []
    for fid in body.file_ids or []:
        packed = load_bytes(ctx.hub_id, str(ctx.user.id), fid)
        if not packed:
            continue
        meta, _data = packed
        note = describe_for_prompt(meta)
        # Inline a short markdown preview when twin exists (saves a tool round)
        md_id = meta.get("md_file_id")
        preview = ""
        if md_id:
            md_packed = load_bytes(ctx.hub_id, str(ctx.user.id), md_id)
            if md_packed:
                preview = md_packed[1].decode("utf-8", errors="replace")[:4000]
                note += f"\n--- preview (md_file_id={md_id}) ---\n{preview}\n--- end preview ---"
        elif meta.get("llm_ready"):
            preview = _data.decode("utf-8", errors="replace")[:4000]
            note += f"\n--- preview ---\n{preview}\n--- end preview ---"
        file_notes.append(note)
    if file_notes:
        safe_user_text = (
            (safe_user_text + "\n\n" if safe_user_text else "")
            + "Attached Hub files (office docs are converted to Markdown for cheap reading):\n- "
            + "\n- ".join(file_notes)
            + "\nPrefer hub_file_read on md_file_id when present."
        )
    if body.image_base64 and not safe_user_text.strip():
        safe_user_text = (
            "Пользователь прислал изображение. Распознай текст (OCR) и опиши объекты/сцену."
        )

    router = ModelRouter(settings, mock=os.getenv("LLM_MOCK", "0") == "1")
    prefs = resolve_prefs(
        model_pref=getattr(ctx.user, "preferred_model_tier", None) or "auto",
        thinking_pref=body.thinking_level or getattr(ctx.user, "thinking_level", None) or "auto",
        session_mode=mode if not operator_on else "agent",
        request_tier=body.model_tier,
        # Auto-routed agents change persona only; don't let them force strong billing
        agent_tier=(agent.model_tier if agent and explicit_agent else None),
        operator_on=operator_on,
        boost=body.boost,
    )
    # When user chose model=auto, ignore sticky conversation tier from older strong turns
    model_pref_now = getattr(ctx.user, "preferred_model_tier", None) or "auto"
    if model_pref_now == "auto":
        tier = prefs.tier
    else:
        tier = prefs.tier or conv.model_tier
    # Vision needs a vision-capable OpenAI model (not deepseek cheap)
    if body.image_base64 and (tier or "cheap") in {"nano", "cheap"}:
        tier = "standard"
    # Presentations / research decks need a stronger model + tool loops
    _msg_l = (body.message or "").lower()
    _is_deck = any(
        k in _msg_l
        for k in ("презентац", "презу", "pptx", "слайд", "pitch", "presentation", "deck")
    )
    _is_doc = any(
        k in _msg_l
        for k in (
            "документ",
            "тз",
            "спецификац",
            "readme",
            "отчёт",
            "отчет",
            "docx",
            "напиши файл",
            "markdown",
            "инструкц",
        )
    )
    if (_is_deck or _is_doc) and (tier or "cheap") in {"nano", "cheap"}:
        tier = "standard"
    if _is_deck and prefs.thinking in {"minimal", "low"}:
        prefs.thinking = "medium"
        prefs.thinking_system = (
            "Сначала исследуй источники инструментами (web_fetch/http_request), "
            "кратко зафиксируй факты и визуальный стиль, затем собери pptx через doc_create. "
            "Не выдумывай бренд и продукт."
        )
    elif _is_doc and prefs.thinking in {"minimal", "low"}:
        prefs.thinking = "medium"
        prefs.thinking_system = (
            "Пиши структуру: summary → секции → риски → DoD. "
            "Исследуй URL/файлы инструментами. Отдавай md (и docx по запросу) через doc_create."
        )
    if prefs.thinking_system:
        system_extra = "\n\n".join(x for x in [system_extra, prefs.thinking_system] if x)
    if _is_deck:
        system_extra += (
            "\n\nDECK MODE: Before doc_create(pptx), you MUST web_fetch any URLs/GitHub "
            "the user mentioned. Summarize findings (offer, stack, tone, colors). "
            "Use slide layouts title/section/bullets/two_col/quote/closing and a theme. "
            "If user asked for инструкцию — also doc_create(md) with speaker notes."
        )
    if _is_doc and not _is_deck:
        system_extra += (
            "\n\nDOC MODE: Deliver a real file via doc_create (prefer md; add docx if useful). "
            "Use uploaded Markdown twins. Research URLs before inventing facts."
        )
    if device_online(str(ctx.user.id)):
        system_extra += "\n\nLocal PC bridge: ONLINE — local_read/write/list/run available."
    else:
        system_extra += (
            "\n\nLocal PC bridge: offline. If user asks to control their PC/VS Code, "
            "tell them to open VS Code with AI Hub extension connected."
        )

    async def _summarize_chunk(prompt: str) -> str:
        # Cheap/nano pass — never boost, no tools
        r = await router.chat(
            messages=[{"role": "user", "content": prompt}],
            session_mode="ask",
            tier="nano",
            boost=False,
            system_extra="Отвечай только валидным JSON-объектом, без markdown.",
        )
        return r.content or ""

    # Rolling summary + knowledge retrieval instead of dumping full history every turn
    ctx_mem = DialogContextService(
        session,
        ctx.hub_id,
        ctx.user.id,
        summarize=_summarize_chunk,
    )
    built = await ctx_mem.build(
        conversation_id=conv.id,
        user_text=safe_user_text,
        chat_title=conv.title or "",
    )
    if built.system_extra:
        system_extra = "\n\n".join(x for x in [system_extra, built.system_extra] if x)

    await conv_svc.add_message(
        conv.id,
        role="user",
        content=safe_user_text or "(image)",
        channel=body.channel,
        meta={"has_image": bool(body.image_base64), "file_ids": body.file_ids or []},
    )
    if body.image_base64:
        mime = (body.image_mime or "image/jpeg").split(";")[0].strip() or "image/jpeg"
        # data-uri must not include whitespace/newlines from transport
        b64 = "".join(str(body.image_base64).split())
        user_content: Any = [
            {"type": "text", "text": safe_user_text},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ]
    else:
        user_content = safe_user_text
    llm_messages = [*built.messages, {"role": "user", "content": user_content}]

    outbound_files: list[dict] = []

    def _tool_exec(name: str, args: dict) -> dict:
        if name == "ssh_run" and not operator_on:
            return {
                "ok": False,
                "error": "ssh_run requires Operator Mode (/operator on). HTTP/web tools work without it.",
            }
        call_args = dict(args or {})
        if name == "http_request" and operator_on:
            call_args["_allow_private"] = True
        result = execute_tool_call(
            name,
            call_args,
            user_id=str(ctx.user.id),
            hub_id=ctx.hub_id,
            channel=body.channel or "web",
            approved=False,
        )
        if result.get("attach_to_reply") and result.get("file_id"):
            packed = load_bytes(ctx.hub_id, str(ctx.user.id), str(result["file_id"]))
            if packed:
                meta, data = packed
                outbound_files.append(
                    {
                        "file_id": meta["id"],
                        "filename": meta["filename"],
                        "content_type": meta["content_type"],
                        "size": meta["size"],
                        "hex": data.hex() if len(data) <= 12_000_000 else "",
                        "too_large": len(data) > 12_000_000,
                    }
                )
        return result

    tools: list[dict] = [
        WEB_FETCH_SPEC,
        HTTP_REQUEST_SPEC,
        HUB_FILE_READ_SPEC,
        HUB_FILE_WRITE_SPEC,
        DOC_CREATE_SPEC,
        SKILLS_LIST_SPEC,
        SKILLS_APPLY_SPEC,
        *LOCAL_TOOL_SPECS,
    ]
    if operator_on:
        tools.extend(SSH_TOOL_SPECS)

    active = HUB_CONTROL.start(
        hub_id=ctx.hub_id,
        user_id=str(ctx.user.id),
        email=ctx.user.email,
        channel=body.channel or "web",
        kind="voice" if body.channel == "telegram" and getattr(body, "_voice", False) else "chat",
        preview=(safe_user_text or "(image)")[:240],
    )
    try:
        result = await router.chat(
            messages=llm_messages,
            session_mode=mode if not operator_on else "agent",
            tier=tier,
            boost=prefs.boost,
            system_extra=system_extra,
            tools=tools,
            tool_executor=_tool_exec,
            abort_check=lambda: HUB_CONTROL.is_aborted(active.id),
            thinking_level=prefs.thinking,
            max_tool_rounds=12 if (_is_deck or _is_doc) else 8,
        )
    except (RequestAborted, asyncio.CancelledError):
        HUB_CONTROL.finish(active.id)
        await conv_svc.add_message(
            conv.id,
            role="assistant",
            content="⏹ Запрос прерван оператором.",
            channel=body.channel,
            meta={"aborted": True, "request_id": active.id},
        )
        await session.commit()
        raise HTTPException(499, f"Aborted:{active.id}") from None
    finally:
        HUB_CONTROL.finish(active.id)

    conv.model_tier = result.tier.value
    footer = format_usage_footer(
        model=result.model,
        tier=result.tier.value,
        thinking=prefs.thinking,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        cost_usd=result.cost_usd,
        provider=result.provider,
        mocked=result.mocked,
    )
    await conv_svc.add_message(
        conv.id,
        role="assistant",
        content=result.content,
        channel=body.channel,
        meta={
            "model": result.model,
            "tier": result.tier.value,
            "agent_id": agent_id,
            "request_id": active.id,
            "thinking": prefs.thinking,
            "model_pref": prefs.model_pref,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
            "cost_usd": result.cost_usd,
            "provider": result.provider,
            "ctx_hot": built.hot_count,
            "ctx_knowledge": built.knowledge_hits,
            "ctx_compacted": built.compacted,
            "ctx_summary_chars": built.summary_chars,
        },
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
        pending_approvals=result.pending_approvals,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        thinking_level=prefs.thinking,
        model_pref=prefs.model_pref,
        provider=result.provider,
        usage_footer=footer,
        attachments=outbound_files or None,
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
        chat_title = None
        chat_id = str(user.active_conversation_id) if user.active_conversation_id else None
        if user.active_conversation_id:
            conv_svc = ConversationService(session, settings.hub_id, user.id)
            cur = await conv_svc.get(user.active_conversation_id)
            if cur:
                chat_title = cur.title
        return {
            "email": user.email,
            "role": user.role.value,
            "mode": user.default_session_mode,
            "voice_reply": getattr(user, "voice_reply_mode", None) or "mirror",
            "chat_id": chat_id,
            "chat_title": chat_title,
            "model_pref": getattr(user, "preferred_model_tier", None) or "auto",
            "thinking": getattr(user, "thinking_level", None) or "auto",
            "operator": bool(
                user.operator_mode_enabled
                and user.operator_mode_until
                and user.operator_mode_until > datetime.now(UTC)
            ),
            "operator_until": user.operator_mode_until.isoformat() if user.operator_mode_until else None,
            "lockdown": HUB_CONTROL.lockdown_status(),
            "active_count": len(HUB_CONTROL.list_active(hub_id=settings.hub_id)),
        }

    def _require_owner() -> None:
        if user.role != Role.OWNER:
            raise HTTPException(403, "Только owner")

    if action == "usage":
        _require_owner()
        days = int(body.get("days") or 30)
        days = max(1, min(days, 365))
        hub_cfg = settings.load_hub_config()
        guard = BudgetGuard(UsageLedger(session, settings.hub_id), hub_cfg.budgets)
        summary = await guard.usage_summary(user.id)
        since = datetime.now(UTC) - timedelta(days=days)
        q = select(UsageRecord).where(
            UsageRecord.hub_id == settings.hub_id,
            UsageRecord.created_at >= since,
        )
        result = await session.execute(q.order_by(UsageRecord.created_at.desc()).limit(5000))
        rows = list(result.scalars().all())
        payload = [
            {
                "id": str(r.id),
                "user_id": str(r.user_id),
                "model": r.model,
                "tier": r.tier,
                "session_mode": r.session_mode,
                "agent_id": r.agent_id or "",
                "prompt_tokens": r.prompt_tokens,
                "completion_tokens": r.completion_tokens,
                "cost_usd": r.cost_usd,
                "created_at": r.created_at.isoformat() if r.created_at else "",
            }
            for r in rows
        ]
        buf = io.StringIO()
        fields = list(payload[0].keys()) if payload else [
            "id",
            "user_id",
            "model",
            "tier",
            "session_mode",
            "agent_id",
            "prompt_tokens",
            "completion_tokens",
            "cost_usd",
            "created_at",
        ]
        writer = csv.DictWriter(buf, fieldnames=fields)
        writer.writeheader()
        for row in payload:
            writer.writerow(row)
        return {
            "ok": True,
            "summary": summary,
            "days": days,
            "rows": len(payload),
            "csv": buf.getvalue(),
            "filename": f"usage_{settings.hub_id}_{days}d.csv",
        }

    if action == "active":
        _require_owner()
        return {"ok": True, "active": HUB_CONTROL.list_active(hub_id=settings.hub_id)}

    if action == "abort":
        _require_owner()
        target = str(body.get("request_id") or body.get("id") or "").strip().lower()
        if target in {"", "all", "*"}:
            out = HUB_CONTROL.abort_all(hub_id=settings.hub_id)
            await write_audit(
                session,
                hub_id=settings.hub_id,
                user_id=user.id,
                action="hub.abort_all",
                details={"count": out.get("count")},
            )
            await session.commit()
            return out
        out = HUB_CONTROL.abort(target)
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="hub.abort",
            details={"request_id": target, "ok": out.get("ok")},
        )
        await session.commit()
        return out

    if action == "lock":
        _require_owner()
        reason = str(body.get("reason") or "emergency lockdown")
        state = HUB_CONTROL.lock(user_id=str(user.id), email=user.email, reason=reason)
        # Also abort everything in flight
        aborted = HUB_CONTROL.abort_all(hub_id=settings.hub_id)
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="hub.lock",
            details={"reason": reason, "aborted": aborted.get("count")},
        )
        await session.commit()
        return {"ok": True, "lockdown": state, "aborted": aborted}

    if action == "unlock":
        _require_owner()
        try:
            state = HUB_CONTROL.unlock(user_id=str(user.id))
        except PermissionError as exc:
            # Same owner role, but different locker — allow force if still owner
            if str(body.get("force") or "").lower() in {"1", "true", "yes"}:
                state = HUB_CONTROL.force_unlock_owner(user_id=str(user.id), email=user.email)
            else:
                raise HTTPException(403, str(exc)) from exc
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="hub.unlock",
            details=state,
        )
        await session.commit()
        return {"ok": True, "lockdown": state}

    if action == "voice":
        mode = str(body.get("mode") or "").lower()
        if mode not in {"off", "on", "mirror"}:
            raise HTTPException(400, "voice mode must be off|on|mirror")
        user.voice_reply_mode = mode
        await session.commit()
        return {"ok": True, "voice_reply": mode}

    if action == "model":
        from ai_hub_llm.prefs import VALID_TIERS

        pref = str(body.get("tier") or body.get("model") or "").lower()
        if pref not in VALID_TIERS:
            raise HTTPException(400, "model must be auto|nano|cheap|standard|strong")
        user.preferred_model_tier = pref
        await session.commit()
        return {"ok": True, "model_pref": pref}

    if action == "think":
        from ai_hub_llm.prefs import VALID_THINKING

        level = str(body.get("level") or body.get("thinking") or "").lower()
        if level not in VALID_THINKING:
            raise HTTPException(400, "think must be auto|minimal|low|medium|high")
        user.thinking_level = level
        await session.commit()
        return {"ok": True, "thinking": level}

    if action == "newchat":
        conv_svc = ConversationService(session, settings.hub_id, user.id)
        title = str(body.get("title") or "").strip() or "Новый чат"
        conv = await conv_svc.start_new(
            session_mode=user.default_session_mode or "ask",
            channel="telegram",
            title=title[:120],
        )
        await session.commit()
        return {
            "ok": True,
            "conversation_id": str(conv.id),
            "title": conv.title,
            "note": "new subject chat; knowledge (user-wide) kept",
        }

    if action == "chats":
        conv_svc = ConversationService(session, settings.hub_id, user.id)
        items = await conv_svc.list(limit=20)
        sticky = str(user.active_conversation_id) if user.active_conversation_id else None
        return {
            "ok": True,
            "active_id": sticky,
            "chats": [
                {
                    "id": str(c.id),
                    "title": c.title,
                    "channel": c.channel,
                    "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                    "active": sticky == str(c.id),
                }
                for c in items
            ],
        }

    if action == "chat_switch":
        conv_svc = ConversationService(session, settings.hub_id, user.id)
        ref = str(body.get("ref") or "").strip()
        if not ref:
            raise HTTPException(400, "ref required (id or title)")
        conv = await conv_svc.find_by_ref(ref)
        if not conv:
            raise HTTPException(404, f"Chat not found: {ref}")
        await conv_svc.set_sticky(conv.id)
        await session.commit()
        return {
            "ok": True,
            "conversation_id": str(conv.id),
            "title": conv.title,
        }

    if action == "chat_delete":
        conv_svc = ConversationService(session, settings.hub_id, user.id)
        ref = str(body.get("ref") or "").strip()
        if not ref:
            # delete active chat
            if not user.active_conversation_id:
                raise HTTPException(400, "Нет активного чата. Укажите: /chat delete Имя")
            conv = await conv_svc.get(user.active_conversation_id)
        else:
            conv = await conv_svc.find_by_ref(ref)
        if not conv:
            raise HTTPException(404, f"Chat not found: {ref or 'active'}")
        cid = conv.id
        title = conv.title
        await DialogContextService(session, settings.hub_id, user.id).clear_summary(cid)
        # soft-delete dialog_summary already cleared; remove knowledge tagged with this conv? keep user knowledge
        ok = await conv_svc.delete(cid)
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="chat.delete",
            details={"conversation_id": str(cid), "title": title},
        )
        await session.commit()
        sticky = str(user.active_conversation_id) if user.active_conversation_id else None
        return {
            "ok": ok,
            "deleted_id": str(cid),
            "title": title,
            "active_id": sticky,
        }

    if action == "memory_delete":
        mem = MemoryService(session, settings.hub_id, user.id)
        key = str(body.get("key") or "").strip()
        query = str(body.get("query") or "").strip()
        if key:
            ok = await mem.forget_by_key(scope="knowledge", key=key)
            # also try exact id
            if not ok:
                try:
                    ok = await mem.forget(uuid.UUID(key))
                except ValueError:
                    ok = False
            await write_audit(
                session,
                hub_id=settings.hub_id,
                user_id=user.id,
                action="memory.delete",
                details={"key": key, "ok": ok},
            )
            await session.commit()
            return {"ok": ok, "deleted": 1 if ok else 0, "key": key}
        if query:
            n = await mem.forget_knowledge_matching(query)
            await write_audit(
                session,
                hub_id=settings.hub_id,
                user_id=user.id,
                action="memory.delete_match",
                details={"query": query, "count": n},
            )
            await session.commit()
            return {"ok": n > 0, "deleted": n, "query": query}
        raise HTTPException(400, "Укажите key или query")

    if action == "memory":
        conv_svc = ConversationService(session, settings.hub_id, user.id)
        ctx_mem = DialogContextService(session, settings.hub_id, user.id)
        sticky_id = user.active_conversation_id
        if not sticky_id:
            cont = await conv_svc.continuum_for_user()
            sticky_id = cont.id if cont else None
        summary = await ctx_mem.get_summary(sticky_id) if sticky_id else ""
        q = str(body.get("query") or "").strip()
        if q:
            hits = await ctx_mem.recall(q, limit=10)
        else:
            from ai_hub_core.models import MemoryItem
            from sqlalchemy import select as sq

            result = await session.execute(
                sq(MemoryItem)
                .where(
                    MemoryItem.hub_id == settings.hub_id,
                    MemoryItem.user_id == user.id,
                    MemoryItem.deleted.is_(False),
                    MemoryItem.scope == "knowledge",
                )
                .order_by(MemoryItem.updated_at.desc())
                .limit(15)
            )
            hits = list(result.scalars().all())
        return {
            "ok": True,
            "conversation_id": str(sticky_id) if sticky_id else None,
            "summary": summary or "(пусто)",
            "knowledge": [
                {
                    "id": str(h.id),
                    "key": h.key,
                    "content": h.content[:400],
                    "topics": (h.meta or {}).get("topics") or [],
                }
                for h in hits
            ],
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


def _voice_reply_payload(reply: str, *, want_voice: bool) -> dict:
    if not want_voice or not reply.strip():
        return {"voice": False}
    try:
        from ai_hub_voice import synthesize_ogg_opus

        audio = synthesize_ogg_opus(reply)
        if not audio:
            return {"voice": False, "voice_error": "empty_tts"}
        return {"voice": True, "audio_hex": audio.hex()}
    except Exception as exc:  # noqa: BLE001 — surface TTS failure to bot without 500
        return {"voice": False, "voice_error": str(exc)}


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
    from ai_hub_voice import detect_voice_intent, should_reply_with_voice

    from ai_hub_api.schemas import ChatRequest

    intent = detect_voice_intent(str(body.get("text") or ""))
    text = intent.text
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
    want_voice = should_reply_with_voice(
        mode=getattr(user, "voice_reply_mode", None) or "mirror",
        input_was_voice=False,
        force_voice=intent.force_voice,
        force_text=intent.force_text,
    )
    out = {
        "reply": resp.reply,
        "conversation_id": str(resp.conversation_id),
        "mode": mode,
        "operator": op_on,
        "voice_reply_mode": getattr(user, "voice_reply_mode", None) or "mirror",
        "pending_approvals": resp.pending_approvals or [],
        "model": resp.model,
        "tier": resp.tier,
        "provider": resp.provider,
        "thinking_level": resp.thinking_level,
        "model_pref": resp.model_pref,
        "prompt_tokens": resp.prompt_tokens,
        "completion_tokens": resp.completion_tokens,
        "cost_usd": resp.cost_usd,
        "usage_footer": resp.usage_footer,
        "attachments": resp.attachments or [],
    }
    # Don't TTS approval prompts — text + buttons only
    if not (resp.pending_approvals or []):
        out.update(_voice_reply_payload(resp.reply, want_voice=want_voice))
    else:
        out["voice"] = False
    return out


@app.post("/api/v1/channels/telegram/approve")
async def telegram_approve(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    """Approve or reject a pending dangerous Operator action."""
    _require_bot(x_bot_secret)
    user = await _user_by_telegram(session, settings.hub_id, str(body.get("telegram_user_id")))
    from ai_hub_agents.approvals import reject_pending, take_pending
    from ai_hub_agents.ssh_tool import execute_tool_call

    approval_id = str(body.get("approval_id") or "")
    decision = str(body.get("decision") or "").lower()
    if decision in {"reject", "deny", "no", "0", "false"}:
        ok = reject_pending(approval_id, user_id=str(user.id))
        await write_audit(
            session,
            hub_id=settings.hub_id,
            user_id=user.id,
            action="operator.approve.reject",
            details={"approval_id": approval_id, "ok": ok},
        )
        await session.commit()
        return {"ok": ok, "decision": "reject", "message": "Отклонено." if ok else "Заявка не найдена/истекла."}

    pending = take_pending(approval_id, user_id=str(user.id))
    if not pending:
        return {"ok": False, "decision": "approve", "message": "Заявка не найдена или истекла (15 мин)."}

    result = execute_tool_call(
        pending.tool,
        {"host": pending.host, "command": pending.command, **(pending.meta or {})},
        user_id=str(user.id),
        hub_id=settings.hub_id,
        channel="telegram",
        approved=True,
    )
    await write_audit(
        session,
        hub_id=settings.hub_id,
        user_id=user.id,
        action="operator.approve.execute",
        details={
            "approval_id": approval_id,
            "host": pending.host,
            "command": pending.command[:500],
            "ok": result.get("ok"),
            "exit_code": result.get("exit_code"),
        },
    )
    await session.commit()

    stdout = (result.get("stdout") or "")[-3500:]
    stderr = (result.get("stderr") or "")[-1500:]
    err = result.get("error") or ""
    parts = [
        f"{'✅ Выполнено' if result.get('ok') else '⚠️ Ошибка'} на `{pending.host}`",
        f"```\n{pending.command}\n```",
    ]
    if stdout:
        parts.append(f"stdout:\n```\n{stdout}\n```")
    if stderr:
        parts.append(f"stderr:\n```\n{stderr}\n```")
    if err:
        parts.append(f"error: {err}")
    return {
        "ok": bool(result.get("ok")),
        "decision": "approve",
        "message": "\n".join(parts),
        "result": {k: result.get(k) for k in ("ok", "exit_code", "error", "host")},
    }


@app.post("/api/v1/channels/telegram/voice")
async def telegram_voice(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    _require_bot(x_bot_secret)
    user = await _user_by_telegram(session, settings.hub_id, str(body.get("telegram_user_id")))
    from ai_hub_voice import detect_voice_intent, should_reply_with_voice, transcribe_audio

    from ai_hub_api.schemas import ChatRequest

    raw_hex = str(body.get("audio_b64") or body.get("audio_hex") or "")
    try:
        audio = bytes.fromhex(raw_hex) if raw_hex else b""
    except ValueError as exc:
        raise HTTPException(400, "audio must be hex-encoded") from exc

    try:
        transcript = transcribe_audio(audio, language=os.getenv("WHISPER_LANGUAGE", "ru") or None)
    except Exception as exc:  # noqa: BLE001
        import logging

        logging.getLogger("ai_hub_api.voice").exception("STT failed")
        raise HTTPException(502, f"STT failed: {exc}") from exc
    if not transcript:
        transcript = "(пустое голосовое — не разобрал речь)"

    intent = detect_voice_intent(transcript)
    ctx = AuthContext(user=user, hub_id=settings.hub_id, role=user.role)
    op_on = bool(
        user.operator_mode_enabled
        and user.operator_mode_until
        and user.operator_mode_until > datetime.now(UTC)
    )
    mode = "agent" if op_on else (user.default_session_mode or "ask")
    resp = await chat(
        ChatRequest(
            message=intent.text,
            session_mode=mode,
            channel="telegram",
            auto_route=True,
        ),
        ctx=ctx,
        session=session,
        settings=settings,
    )
    want_voice = should_reply_with_voice(
        mode=getattr(user, "voice_reply_mode", None) or "mirror",
        input_was_voice=True,
        force_voice=intent.force_voice,
        force_text=intent.force_text,
    )
    out = {
        "transcript": transcript,
        "reply": resp.reply,
        "conversation_id": str(resp.conversation_id),
        "mode": mode,
        "operator": op_on,
        "voice_reply_mode": getattr(user, "voice_reply_mode", None) or "mirror",
        "pending_approvals": resp.pending_approvals or [],
        "model": resp.model,
        "tier": resp.tier,
        "provider": resp.provider,
        "thinking_level": resp.thinking_level,
        "model_pref": resp.model_pref,
        "prompt_tokens": resp.prompt_tokens,
        "completion_tokens": resp.completion_tokens,
        "cost_usd": resp.cost_usd,
        "usage_footer": resp.usage_footer,
    }
    if not (resp.pending_approvals or []):
        out.update(_voice_reply_payload(resp.reply, want_voice=want_voice))
    else:
        out["voice"] = False
    out["attachments"] = resp.attachments or []
    return out


def _tg_chat_out(resp, *, mode: str, op_on: bool, user: User) -> dict:
    return {
        "reply": resp.reply,
        "conversation_id": str(resp.conversation_id),
        "mode": mode,
        "operator": op_on,
        "voice_reply_mode": getattr(user, "voice_reply_mode", None) or "mirror",
        "pending_approvals": resp.pending_approvals or [],
        "model": resp.model,
        "tier": resp.tier,
        "provider": resp.provider,
        "thinking_level": resp.thinking_level,
        "model_pref": resp.model_pref,
        "prompt_tokens": resp.prompt_tokens,
        "completion_tokens": resp.completion_tokens,
        "cost_usd": resp.cost_usd,
        "usage_footer": resp.usage_footer,
        "attachments": resp.attachments or [],
        "voice": False,
    }


@app.post("/api/v1/channels/telegram/photo")
async def telegram_photo(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    """Vision: user sent a photo — OCR + objects via multimodal model."""
    _require_bot(x_bot_secret)
    user = await _user_by_telegram(session, settings.hub_id, str(body.get("telegram_user_id")))
    import base64

    from ai_hub_api.schemas import ChatRequest

    raw_hex = str(body.get("image_hex") or "")
    try:
        raw = bytes.fromhex(raw_hex) if raw_hex else b""
    except ValueError as exc:
        raise HTTPException(400, "image_hex must be hex") from exc
    if not raw:
        raise HTTPException(400, "empty image")
    mime = str(body.get("mime") or "image/jpeg")
    caption = str(body.get("caption") or body.get("text") or "").strip()
    meta = save_bytes(
        hub_id=settings.hub_id,
        user_id=str(user.id),
        data=raw,
        filename=str(body.get("filename") or "photo.jpg"),
        content_type=mime,
        source="telegram_photo",
    )
    ctx = AuthContext(user=user, hub_id=settings.hub_id, role=user.role)
    op_on = bool(
        user.operator_mode_enabled
        and user.operator_mode_until
        and user.operator_mode_until > datetime.now(UTC)
    )
    mode = "agent" if op_on else (user.default_session_mode or "ask")
    resp = await chat(
        ChatRequest(
            message=caption
            or "Распознай текст на фото (OCR) и кратко опиши объекты/сцену.",
            session_mode=mode,
            channel="telegram",
            auto_route=True,
            image_base64=base64.b64encode(raw).decode("ascii"),
            image_mime=mime,
            file_ids=[meta["id"]],
        ),
        ctx=ctx,
        session=session,
        settings=settings,
    )
    out = _tg_chat_out(resp, mode=mode, op_on=op_on, user=user)
    out["file_id"] = meta["id"]
    return out


@app.post("/api/v1/channels/telegram/document")
async def telegram_document(
    body: dict,
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bot_secret: str | None = Header(default=None),
) -> dict:
    """User uploaded a file — store + ask model (hub_file_read)."""
    _require_bot(x_bot_secret)
    user = await _user_by_telegram(session, settings.hub_id, str(body.get("telegram_user_id")))
    from ai_hub_api.schemas import ChatRequest

    raw_hex = str(body.get("file_hex") or "")
    try:
        raw = bytes.fromhex(raw_hex) if raw_hex else b""
    except ValueError as exc:
        raise HTTPException(400, "file_hex must be hex") from exc
    if not raw:
        raise HTTPException(400, "empty file")
    if len(raw) > 12_000_000:
        raise HTTPException(413, "file too large (max 12MB)")
    filename = str(body.get("filename") or "upload.bin")
    mime = str(body.get("mime") or "application/octet-stream")
    caption = str(body.get("caption") or body.get("text") or "").strip()
    stored = save_upload_for_llm(
        hub_id=settings.hub_id,
        user_id=str(user.id),
        data=raw,
        filename=filename,
        content_type=mime,
        source="telegram_document",
    )
    meta = stored["original"]
    md_meta = stored.get("md")
    file_ids = [meta["id"]]
    if md_meta:
        file_ids.append(md_meta["id"])
    ctx = AuthContext(user=user, hub_id=settings.hub_id, role=user.role)
    op_on = bool(
        user.operator_mode_enabled
        and user.operator_mode_until
        and user.operator_mode_until > datetime.now(UTC)
    )
    mode = "agent" if op_on else (user.default_session_mode or "ask")
    conv_note = ""
    if md_meta:
        conv_note = (
            f" Файл сконвертирован в Markdown для модели: "
            f"{md_meta['filename']} (md_file_id={md_meta['id']}, из {stored['convert'].get('format')})."
        )
    elif stored.get("convert") and not stored["convert"].get("ok"):
        conv_note = f" Автоконверт в MD не удался: {stored['convert'].get('note') or 'n/a'}."
    prompt = (
        caption
        or f"Пользователь загрузил файл {filename}.{conv_note} "
        f"Опирайся на Markdown-версию, кратко опиши и спроси что сделать дальше."
    )
    if caption and conv_note:
        prompt = caption + conv_note
    # Images as documents → vision path
    image_b64 = None
    image_mime = None
    if mime.startswith("image/"):
        import base64

        image_b64 = base64.b64encode(raw).decode("ascii")
        image_mime = mime
    resp = await chat(
        ChatRequest(
            message=prompt,
            session_mode=mode,
            channel="telegram",
            auto_route=True,
            file_ids=file_ids,
            image_base64=image_b64,
            image_mime=image_mime,
        ),
        ctx=ctx,
        session=session,
        settings=settings,
    )
    out = _tg_chat_out(resp, mode=mode, op_on=op_on, user=user)
    out["file_id"] = meta["id"]
    out["md_file_id"] = md_meta["id"] if md_meta else None
    # Also send the markdown twin back so user can keep the OSS-friendly copy
    if md_meta:
        packed = load_bytes(settings.hub_id, str(user.id), md_meta["id"])
        if packed:
            m, data = packed
            atts = list(out.get("attachments") or [])
            atts.insert(
                0,
                {
                    "file_id": m["id"],
                    "filename": m["filename"],
                    "content_type": m["content_type"],
                    "size": m["size"],
                    "hex": data.hex() if len(data) <= 12_000_000 else "",
                    "too_large": len(data) > 12_000_000,
                },
            )
            out["attachments"] = atts
    return out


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


@app.post("/api/v1/devices/jobs/poll")
async def devices_jobs_poll(
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    """VS Code extension long-polls this to receive local_* tool jobs."""
    heartbeat(str(ctx.user.id))
    job = claim_next(str(ctx.user.id))
    if not job:
        return {"job": None, "online": True}
    return {
        "job": {
            "id": job.id,
            "tool": job.tool,
            "args": job.args,
        },
        "online": True,
    }


@app.post("/api/v1/devices/jobs/{job_id}/result")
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


@app.get("/api/v1/devices/status")
async def devices_status(ctx: AuthContext = Depends(get_current_user)) -> dict:
    return {"online": device_online(str(ctx.user.id)), "user_id": str(ctx.user.id)}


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
