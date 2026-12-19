"""MCP Gateway HTTP process.

Owns STDIO/HTTP MCP sessions and tool execution. API talks to this process over
loopback/service network with a shared gateway token. A crash here must not take
down the API control plane.
"""

from __future__ import annotations

import os
import uuid
from contextlib import asynccontextmanager
from typing import Any

from ai_hub_core.config import get_settings
from ai_hub_core.db import get_engine, init_db
from ai_hub_core.observability.context import deployment_version
from ai_hub_mcp_manager.authz import McpAuthzContext
from ai_hub_mcp_manager.errors import McpInvokeDenied
from ai_hub_mcp_manager.manager import McpManager
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


def _gateway_token() -> str:
    return (os.getenv("AIHUB_MCP_GATEWAY_TOKEN") or "").strip()


def _require_gateway_auth(
    authorization: str | None = Header(default=None),
    x_aihub_mcp_gateway_token: str | None = Header(default=None, alias="X-AIHUB-MCP-Gateway-Token"),
) -> None:
    expected = _gateway_token()
    if not expected:
        # Dev-only: empty token allows local tests; production compose must set a token.
        if (os.getenv("AIHUB_EXECUTION_PROFILE") or "").lower() in {"production", "prod", "staging"}:
            raise HTTPException(503, "mcp_gateway_token_required")
        return
    bearer = ""
    if authorization and authorization.lower().startswith("bearer "):
        bearer = authorization[7:].strip()
    provided = (x_aihub_mcp_gateway_token or bearer or "").strip()
    if provided != expected:
        raise HTTPException(401, "mcp_gateway_unauthorized")


_session_factory: async_sessionmaker[AsyncSession] | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _session_factory
    settings = get_settings()
    try:
        get_engine()
    except RuntimeError:
        init_db(settings)
    from ai_hub_core.db import _session_factory as sf

    _session_factory = sf
    app.state.ready = True
    yield
    app.state.ready = False


app = FastAPI(title="AI-HUB MCP Gateway", version="0.1.0", lifespan=lifespan)


async def get_session() -> Any:
    if _session_factory is None:
        raise HTTPException(503, "db_not_ready")
    async with _session_factory() as session:
        yield session


class AuthzIn(BaseModel):
    hub_id: str
    user_id: uuid.UUID
    role: str = "member"
    project_id: uuid.UUID | None = None


class InvokeIn(BaseModel):
    server_id: uuid.UUID
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    approved: bool = False
    authz: AuthzIn


class InvokeNamespacedIn(BaseModel):
    tool_id: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    approved: bool = False
    authz: AuthzIn


class DiscoverIn(BaseModel):
    server_id: uuid.UUID
    hub_id: str
    user_id: uuid.UUID | None = None


def _ctx(authz: AuthzIn) -> McpAuthzContext:
    return McpAuthzContext(
        hub_id=authz.hub_id,
        user_id=authz.user_id,
        role=authz.role,
        project_id=authz.project_id,
    )


@app.get("/livez")
async def livez() -> dict[str, Any]:
    return {"status": "ok", "service": "mcp-gateway", "deployment_version": deployment_version()}


@app.get("/readyz")
async def readyz(request: Request) -> JSONResponse:
    ready = bool(getattr(request.app.state, "ready", False))
    body = {
        "status": "ok" if ready else "not_ready",
        "service": "mcp-gateway",
        "deployment_version": deployment_version(),
    }
    return JSONResponse(body, status_code=200 if ready else 503)


@app.post("/v1/mcp/invoke")
async def invoke(
    body: InvokeIn,
    session: AsyncSession = Depends(get_session),
    _: None = Depends(_require_gateway_auth),
) -> dict[str, Any]:
    mgr = McpManager(session, body.authz.hub_id)
    try:
        result = await mgr.invoke(
            server_id=body.server_id,
            tool=body.tool,
            arguments=body.arguments,
            ctx=_ctx(body.authz),
            approved=body.approved,
        )
    except McpInvokeDenied as exc:
        await session.commit()
        raise HTTPException(
            403,
            {
                "error": str(exc),
                "reason_code": getattr(exc, "reason_code", "denied"),
                "decision_id": getattr(exc, "decision_id", None),
            },
        ) from exc
    await session.commit()
    return {"ok": result.ok, "output": result.output}


@app.post("/v1/mcp/invoke_namespaced")
async def invoke_namespaced(
    body: InvokeNamespacedIn,
    session: AsyncSession = Depends(get_session),
    _: None = Depends(_require_gateway_auth),
) -> dict[str, Any]:
    mgr = McpManager(session, body.authz.hub_id)
    try:
        result = await mgr.invoke_namespaced(
            tool_id=body.tool_id,
            arguments=body.arguments,
            ctx=_ctx(body.authz),
            approved=body.approved,
        )
    except McpInvokeDenied as exc:
        await session.commit()
        raise HTTPException(
            403,
            {
                "error": str(exc),
                "reason_code": getattr(exc, "reason_code", "denied"),
                "decision_id": getattr(exc, "decision_id", None),
            },
        ) from exc
    await session.commit()
    return {"ok": result.ok, "output": result.output}


@app.post("/v1/mcp/discover")
async def discover(
    body: DiscoverIn,
    session: AsyncSession = Depends(get_session),
    _: None = Depends(_require_gateway_auth),
) -> dict[str, Any]:
    mgr = McpManager(session, body.hub_id)
    try:
        out = await mgr.discover(body.server_id, user_id=body.user_id)
    except LookupError as exc:
        raise HTTPException(404, "server_not_found") from exc
    await session.commit()
    return out


def create_app() -> FastAPI:
    return app


def run() -> None:
    import uvicorn

    host = os.getenv("AIHUB_MCP_GATEWAY_HOST", "0.0.0.0")
    port = int(os.getenv("AIHUB_MCP_GATEWAY_PORT", "8011"))
    uvicorn.run("ai_hub_mcp_gateway.main:app", host=host, port=port, factory=False)


if __name__ == "__main__":
    run()
