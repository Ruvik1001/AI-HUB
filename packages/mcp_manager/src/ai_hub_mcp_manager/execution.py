"""MCP execution facade — inline (compat) or remote mcp-gateway process.

API/Agent must call these helpers instead of constructing McpManager for invoke/
discover when isolation is required. Default remains ``inline`` so existing
unit tests keep working; Compose production/isolation profile sets
``AIHUB_MCP_EXECUTION=remote``.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_mcp_manager.authz import McpAuthzContext
from ai_hub_mcp_manager.errors import McpInvokeDenied, McpRuntimeError
from ai_hub_mcp_manager.manager import InvokeResult, McpManager

MODE_INLINE = "inline"
MODE_REMOTE = "remote"
_VALID = frozenset({MODE_INLINE, MODE_REMOTE})


def mcp_execution_mode() -> str:
    raw = (os.getenv("AIHUB_MCP_EXECUTION") or MODE_INLINE).strip().lower()
    return raw if raw in _VALID else MODE_INLINE


def mcp_gateway_url() -> str:
    return (os.getenv("AIHUB_MCP_GATEWAY_URL") or "http://127.0.0.1:8011").rstrip("/")


def mcp_gateway_token() -> str:
    return (os.getenv("AIHUB_MCP_GATEWAY_TOKEN") or "").strip()


def mcp_gateway_timeout_sec() -> float:
    try:
        return max(1.0, float(os.getenv("AIHUB_MCP_GATEWAY_TIMEOUT_SEC") or "60"))
    except ValueError:
        return 60.0


@dataclass(frozen=True)
class RemoteGatewayError(Exception):
    code: str
    message: str
    status: int = 503

    def __str__(self) -> str:  # pragma: no cover
        return f"{self.code}:{self.message}"


def _auth_headers() -> dict[str, str]:
    tok = mcp_gateway_token()
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
        headers["X-AIHUB-MCP-Gateway-Token"] = tok
    return headers


def _ctx_payload(ctx: McpAuthzContext) -> dict[str, Any]:
    return {
        "hub_id": ctx.hub_id,
        "user_id": str(ctx.user_id),
        "role": ctx.role,
        "project_id": str(ctx.project_id) if ctx.project_id else None,
    }


async def _remote_post(path: str, body: dict[str, Any]) -> dict[str, Any]:
    url = f"{mcp_gateway_url()}{path}"
    timeout = mcp_gateway_timeout_sec()
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=body, headers=_auth_headers())
    except httpx.TimeoutException as exc:
        raise RemoteGatewayError("mcp_gateway_timeout", str(exc)[:200], status=504) from exc
    except httpx.HTTPError as exc:
        raise RemoteGatewayError("mcp_gateway_unreachable", str(exc)[:200], status=503) from exc
    try:
        data = resp.json()
    except Exception:  # noqa: BLE001
        data = {"ok": False, "error": "mcp_gateway_bad_json", "detail": resp.text[:200]}
    if resp.status_code >= 500:
        raise RemoteGatewayError(
            str(data.get("error") or "mcp_gateway_error"),
            str(data.get("detail") or data.get("message") or resp.reason_phrase)[:200],
            status=resp.status_code,
        )
    if resp.status_code == 403 and data.get("reason_code"):
        raise McpInvokeDenied(
            str(data.get("error") or "denied"),
            reason_code=str(data.get("reason_code")),
            decision_id=data.get("decision_id"),
        )
    if resp.status_code >= 400:
        raise RemoteGatewayError(
            str(data.get("error") or "mcp_gateway_rejected"),
            str(data.get("detail") or data.get("message") or resp.reason_phrase)[:200],
            status=resp.status_code,
        )
    return data if isinstance(data, dict) else {"ok": False, "error": "mcp_gateway_bad_payload"}


async def invoke(
    session: AsyncSession,
    hub_id: str,
    *,
    server_id: uuid.UUID,
    tool: str,
    arguments: dict[str, Any] | None,
    ctx: McpAuthzContext,
    approved: bool = False,
) -> InvokeResult:
    if mcp_execution_mode() == MODE_REMOTE:
        try:
            data = await _remote_post(
                "/v1/mcp/invoke",
                {
                    "server_id": str(server_id),
                    "tool": tool,
                    "arguments": arguments or {},
                    "approved": approved,
                    "authz": _ctx_payload(ctx),
                },
            )
        except RemoteGatewayError as exc:
            return InvokeResult(
                ok=False,
                output={
                    "ok": False,
                    "error": exc.code,
                    "detail": exc.message,
                    "gateway_status": exc.status,
                    "isolated": True,
                },
                decision=None,
            )
        return InvokeResult(
            ok=bool(data.get("ok")),
            output=dict(data.get("output") or data),
            decision=None,
        )
    return await McpManager(session, hub_id).invoke(
        server_id=server_id,
        tool=tool,
        arguments=arguments or {},
        ctx=ctx,
        approved=approved,
    )


async def invoke_namespaced(
    session: AsyncSession,
    hub_id: str,
    *,
    tool_id: str,
    arguments: dict[str, Any] | None,
    ctx: McpAuthzContext,
    approved: bool = False,
) -> InvokeResult:
    if mcp_execution_mode() == MODE_REMOTE:
        try:
            data = await _remote_post(
                "/v1/mcp/invoke_namespaced",
                {
                    "tool_id": tool_id,
                    "arguments": arguments or {},
                    "approved": approved,
                    "authz": _ctx_payload(ctx),
                },
            )
        except RemoteGatewayError as exc:
            return InvokeResult(
                ok=False,
                output={
                    "ok": False,
                    "error": exc.code,
                    "detail": exc.message,
                    "gateway_status": exc.status,
                    "isolated": True,
                },
                decision=None,
            )
        except McpInvokeDenied:
            raise
        return InvokeResult(
            ok=bool(data.get("ok")),
            output=dict(data.get("output") or data),
            decision=None,
        )
    return await McpManager(session, hub_id).invoke_namespaced(
        tool_id=tool_id,
        arguments=arguments,
        ctx=ctx,
        approved=approved,
    )


async def discover(
    session: AsyncSession,
    hub_id: str,
    *,
    server_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    if mcp_execution_mode() == MODE_REMOTE:
        try:
            return await _remote_post(
                "/v1/mcp/discover",
                {
                    "server_id": str(server_id),
                    "user_id": str(user_id) if user_id else None,
                    "hub_id": hub_id,
                },
            )
        except RemoteGatewayError as exc:
            return {
                "ok": False,
                "error": exc.code,
                "detail": exc.message,
                "gateway_status": exc.status,
                "isolated": True,
            }
        except McpRuntimeError as exc:
            return {"ok": False, "error": "mcp_runtime", "detail": str(exc)[:200]}
    return await McpManager(session, hub_id).discover(server_id=server_id, user_id=user_id)
