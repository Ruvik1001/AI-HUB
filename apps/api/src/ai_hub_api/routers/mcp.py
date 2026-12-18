from __future__ import annotations

import uuid

from ai_hub_core.models import Role
from ai_hub_mcp_manager.errors import McpInvokeDenied
from ai_hub_mcp_manager.manager import McpManager
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db, require_roles
from ai_hub_api.schemas import McpGrantIn, McpInvokeIn, McpRegister, McpServerUpdate

router = APIRouter(tags=["mcp"])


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
    return {
        "id": str(s.id),
        "name": s.name,
        "transport": s.transport,
        "enabled": s.enabled,
        "status": getattr(s, "status", None) or (health or {}).get("status") or "unknown",
        "protocol_version": getattr(s, "protocol_version", None)
        or (health or {}).get("protocol_version"),
        "health": health,
        "tool_count": len(tools),
        "config": safe_cfg,
    }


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
    # Admins see disabled; members only enabled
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
    mgr = McpManager(session, ctx.hub_id)
    try:
        out = await mgr.discover(server_id, user_id=ctx.user.id)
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
) -> dict:
    """Granted MCP tools as the model would see them (namespaced ids)."""
    mgr = McpManager(session, ctx.hub_id)
    role = ctx.role.value if hasattr(ctx.role, "value") else str(ctx.role)
    specs = await mgr.tool_specs_for_user(user_id=ctx.user.id, role=role, query=q, limit=limit)
    return {"tools": [s.to_public_dict() for s in specs]}


@router.post("/api/v1/mcp/grants")
async def mcp_grant(
    body: McpGrantIn,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    mgr = McpManager(session, ctx.hub_id)
    g = await mgr.set_grant(
        body.server_id,
        role=body.role,
        user_id=body.user_id,
        tool_allow=body.tool_allow,
        tool_deny=body.tool_deny,
    )
    await session.commit()
    return {"id": str(g.id)}


@router.post("/api/v1/mcp/invoke")
async def mcp_invoke(
    body: McpInvokeIn,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Manual invoke (backward compatible). Chat loop uses namespaced tools."""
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
