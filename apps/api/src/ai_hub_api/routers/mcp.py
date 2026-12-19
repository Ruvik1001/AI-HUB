from __future__ import annotations

import uuid

from ai_hub_core.models import Project, Role
from ai_hub_mcp_manager import execution as mcp_execution
from ai_hub_mcp_manager.authz import SAFE_DENY_MESSAGE, McpAuthzContext
from ai_hub_mcp_manager.capabilities import mcp_capability_report
from ai_hub_mcp_manager.errors import McpInvokeDenied
from ai_hub_mcp_manager.manager import McpManager
from ai_hub_mcp_manager.sdk_runtime import MCP_SDK_VERSION
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db, require_roles
from ai_hub_api.schemas import McpGrantIn, McpInvokeIn, McpRegister, McpServerUpdate

router = APIRouter(tags=["mcp"])

_TRANSPORT_FEATURES = {
    "memory": {"session_reuse": True, "auth": "fixture"},
    "stdio": {"session_reuse": True, "auth": "sandbox_grants", "sandbox_required_in_prod": True},
    "http": {"session_reuse": True, "auth": "egress_allowlist_ssrf", "preferred_name": "streamable_http"},
    "streamable_http": {"session_reuse": True, "auth": "egress_allowlist_ssrf"},
    "streamable-http": {"session_reuse": True, "auth": "egress_allowlist_ssrf"},
    "sse": {"session_reuse": False, "auth": "egress_allowlist_ssrf", "legacy_compat_only": True},
}


def _authz_ctx(ctx: AuthContext, *, project_id: uuid.UUID | None = None) -> McpAuthzContext:
    role = ctx.role.value if hasattr(ctx.role, "value") else str(ctx.role)
    return McpAuthzContext(
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        role=role,
        project_id=project_id,
    )


def _server_public(s, *, strip_secrets: bool = True) -> dict:
    cfg = dict(s.config or {})
    health = cfg.get("_health") if isinstance(cfg.get("_health"), dict) else None
    tools = cfg.get("_discovered_tools") if isinstance(cfg.get("_discovered_tools"), list) else []
    safe_cfg = {
        k: v
        for k, v in cfg.items()
        if not str(k).startswith("_")
        and str(k).lower()
        not in {"authorization", "auth_header", "token", "api_key", "env"}
    }
    if "env" in cfg and strip_secrets:
        safe_cfg["env_keys"] = list((cfg.get("env") or {}).keys()) if isinstance(cfg.get("env"), dict) else []
    lifecycle = (cfg.get("_lifecycle") or (health or {}).get("status") or getattr(s, "status", None) or "unknown")
    transport = (s.transport or "stdio").lower()
    transport_features = _TRANSPORT_FEATURES.get(transport, {"session_reuse": False})
    return {
        "id": str(s.id),
        "name": s.name,
        "transport": s.transport,
        "transport_features": transport_features,
        "sdk_version": MCP_SDK_VERSION,
        "enabled": s.enabled,
        "status": lifecycle,
        "lifecycle": lifecycle,
        "protocol_version": getattr(s, "protocol_version", None)
        or (health or {}).get("protocol_version"),
        "health": health,
        "diagnostics": {
            "status": lifecycle,
            "correlation_id": (health or {}).get("correlation_id"),
            "error": (health or {}).get("error"),
            "category": (health or {}).get("category"),
            "message": (health or {}).get("message"),
            "warnings": (health or {}).get("warnings") or [],
            "cache_hit": (health or {}).get("cache_hit"),
            "discovery_stale": bool(cfg.get("_discovery_stale")),
            "tool_count": len(tools),
            "sdk_version": MCP_SDK_VERSION,
            "transport_features": transport_features,
            "session_reused": bool((health or {}).get("session_reused")),
            "ga_claim": False,
        },
        "tool_count": len(tools),
        "config": safe_cfg,
    }


def _grant_public(g) -> dict:
    return {
        "id": str(g.id),
        "server_id": str(g.server_id),
        "role": g.role,
        "user_id": str(g.user_id) if g.user_id else None,
        "project_id": str(g.project_id) if g.project_id else None,
        "tool_allow": list(g.tool_allow or []),
        "tool_deny": list(g.tool_deny or []),
        "expires_at": g.expires_at.isoformat() if getattr(g, "expires_at", None) else None,
        "revoked_at": g.revoked_at.isoformat() if getattr(g, "revoked_at", None) else None,
        "created_at": g.created_at.isoformat() if getattr(g, "created_at", None) else None,
    }


async def _ensure_project_in_hub(
    session: AsyncSession, hub_id: str, project_id: uuid.UUID
) -> None:
    result = await session.execute(
        select(Project).where(Project.id == project_id, Project.hub_id == hub_id)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(400, "project_not_in_hub")


@router.get("/api/v1/mcp/capabilities")
async def mcp_platform_capabilities(
    _ctx: AuthContext = Depends(get_current_user),
) -> dict:
    """Actual transport/auth features — never reports MCP GA without E2E evidence."""
    return mcp_capability_report()


@router.get("/api/v1/mcp/templates")
async def mcp_templates(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    return McpManager(session, ctx.hub_id).catalog_templates()


@router.get("/api/v1/mcp/servers")
async def mcp_list_servers(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    include_disabled: bool = Query(False),
) -> list[dict]:
    mgr = McpManager(session, ctx.hub_id)
    role = ctx.role.value if hasattr(ctx.role, "value") else str(ctx.role)
    show_disabled = include_disabled and role in {"owner", "admin"}
    servers = await mgr.list_servers(include_disabled=show_disabled)
    return [_server_public(s) for s in servers]


@router.post("/api/v1/mcp/servers")
async def mcp_register(
    body: McpRegister,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    mgr = McpManager(session, ctx.hub_id)
    s = await mgr.register_server(body.name, body.transport, body.config)
    await session.commit()
    return {"id": str(s.id), "name": s.name, "transport": s.transport}


@router.patch("/api/v1/mcp/servers/{server_id}")
async def mcp_update_server(
    server_id: uuid.UUID,
    body: McpServerUpdate,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    mgr = McpManager(session, ctx.hub_id)
    try:
        s = await mgr.update_server(
            server_id,
            enabled=body.enabled,
            config=body.config,
            name=body.name,
        )
    except LookupError as exc:
        raise HTTPException(404, "server_not_found") from exc
    await session.commit()
    return _server_public(s)


@router.delete("/api/v1/mcp/servers/{server_id}")
async def mcp_delete_server(
    server_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    mgr = McpManager(session, ctx.hub_id)
    await mgr.delete_server(server_id)
    await session.commit()
    return {"ok": True}


@router.post("/api/v1/mcp/servers/{server_id}/discover")
async def mcp_discover(
    server_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Discover via execution facade (remote mcp-gateway when configured)."""
    try:
        out = await mcp_execution.discover(
            session, ctx.hub_id, server_id=server_id, user_id=ctx.user.id
        )
    except LookupError as exc:
        raise HTTPException(404, "server_not_found") from exc
    await session.commit()
    return out


@router.get("/api/v1/mcp/servers/{server_id}/tools")
async def mcp_server_tools(
    server_id: uuid.UUID,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    mgr = McpManager(session, ctx.hub_id)
    server = await mgr.get_server(server_id)
    if not server:
        raise HTTPException(404, "server_not_found")
    cfg = server.config or {}
    return {
        "tools": cfg.get("_discovered_tools") or [],
        "resources": cfg.get("_discovered_resources") or [],
        "prompts": cfg.get("_discovered_prompts") or [],
        "health": cfg.get("_health"),
    }


@router.get("/api/v1/mcp/catalog")
async def mcp_catalog_for_chat(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    q: str | None = Query(None),
    limit: int = Query(32, ge=1, le=64),
    project_id: uuid.UUID | None = Query(None),
) -> dict:
    """Granted MCP tools as the model would see them (namespaced ids)."""
    if project_id is not None:
        await _ensure_project_in_hub(session, ctx.hub_id, project_id)
    mgr = McpManager(session, ctx.hub_id)
    specs = await mgr.tool_specs_for_user(
        ctx=_authz_ctx(ctx, project_id=project_id),
        query=q,
        limit=limit,
    )
    return {"tools": [s.to_public_dict() for s in specs]}


@router.get("/api/v1/mcp/grants")
async def mcp_list_grants(
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
    server_id: uuid.UUID | None = Query(None),
    include_revoked: bool = Query(False),
) -> dict:
    mgr = McpManager(session, ctx.hub_id)
    grants = await mgr.list_grants(server_id=server_id, include_revoked=include_revoked)
    return {"grants": [_grant_public(g) for g in grants]}


@router.post("/api/v1/mcp/grants")
async def mcp_grant(
    body: McpGrantIn,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    if body.project_id is not None:
        await _ensure_project_in_hub(session, ctx.hub_id, body.project_id)
    mgr = McpManager(session, ctx.hub_id)
    try:
        g = await mgr.set_grant(
            body.server_id,
            role=body.role,
            user_id=body.user_id,
            project_id=body.project_id,
            tool_allow=body.tool_allow,
            tool_deny=body.tool_deny,
            expires_at=body.expires_at,
            actor_user_id=ctx.user.id,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(404, "server_not_found") from exc
    await session.commit()
    return _grant_public(g)


@router.delete("/api/v1/mcp/grants/{grant_id}")
async def mcp_revoke_grant(
    grant_id: uuid.UUID,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    mgr = McpManager(session, ctx.hub_id)
    g = await mgr.revoke_grant(grant_id, actor_user_id=ctx.user.id)
    if not g:
        # Same safe message whether missing or cross-hub
        raise HTTPException(404, SAFE_DENY_MESSAGE)
    await session.commit()
    return {"ok": True, "id": str(g.id), "revoked_at": g.revoked_at.isoformat() if g.revoked_at else None}


@router.post("/api/v1/mcp/invoke")
async def mcp_invoke(
    body: McpInvokeIn,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Manual invoke. AuthZ from authenticated identity; project_id on body is ignored for authz."""
    # Intentional: do not take project/hub/user from body for authority.
    # Optional body.project_id only if verified as membership — use query on catalog instead.
    project_id = body.project_id
    if project_id is not None:
        await _ensure_project_in_hub(session, ctx.hub_id, project_id)
    try:
        result = await mcp_execution.invoke(
            session,
            ctx.hub_id,
            server_id=body.server_id,
            tool=body.tool,
            arguments=body.arguments,
            ctx=_authz_ctx(ctx, project_id=project_id),
            approved=bool(body.approved),
        )
    except McpInvokeDenied as exc:
        await session.commit()
        raise HTTPException(
            403,
            {
                "error": SAFE_DENY_MESSAGE,
                "reason_code": getattr(exc, "reason_code", SAFE_DENY_MESSAGE),
                "decision_id": getattr(exc, "decision_id", None),
            },
        ) from exc
    await session.commit()
    return result.output
