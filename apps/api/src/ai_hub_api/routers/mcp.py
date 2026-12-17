from __future__ import annotations

from ai_hub_core.models import Role
from ai_hub_mcp_manager.manager import McpInvokeDenied, McpManager
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db, require_roles
from ai_hub_api.schemas import (
    McpGrantIn,
    McpInvokeIn,
    McpRegister,
)

router = APIRouter(tags=['mcp'])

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
) -> list[dict]:
    mgr = McpManager(session, ctx.hub_id)
    servers = await mgr.list_servers()
    return [
        {
            "id": str(s.id),
            "name": s.name,
            "transport": s.transport,
            "enabled": s.enabled,
        }
        for s in servers
    ]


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


