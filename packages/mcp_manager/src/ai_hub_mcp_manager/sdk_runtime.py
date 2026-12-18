"""MCP client runtime backed by official Python SDK (v2.x)."""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any

import httpx2
from mcp import Client, StdioServerParameters
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamable_http_client

from ai_hub_mcp_manager.errors import McpRuntimeError
from ai_hub_mcp_manager.fixtures import get_fixture
from ai_hub_mcp_manager.sandbox.contracts import DEFAULT_LIMITS, limits_from_config
from ai_hub_mcp_manager.sandbox.resolve import (
    cleanup_stdio_launch,
    prepare_stdio_launch,
    sandbox_audit_metadata,
)

log = logging.getLogger(__name__)


@dataclass
class DiscoverResult:
    protocol_version: str | None
    server_info: dict[str, Any]
    capabilities: dict[str, Any]
    tools: list[dict[str, Any]] = field(default_factory=list)
    resources: list[dict[str, Any]] = field(default_factory=list)
    prompts: list[dict[str, Any]] = field(default_factory=list)


def _tool_to_dict(tool: Any) -> dict[str, Any]:
    schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) or {}
    out_schema = getattr(tool, "output_schema", None) or getattr(tool, "outputSchema", None)
    ann = getattr(tool, "annotations", None)
    ann_d = ann.model_dump(exclude_none=True) if hasattr(ann, "model_dump") else (ann or {})
    return {
        "name": tool.name,
        "description": tool.description or "",
        "input_schema": schema if isinstance(schema, dict) else {},
        "output_schema": out_schema if isinstance(out_schema, dict) else None,
        "annotations": ann_d if isinstance(ann_d, dict) else {},
    }


def _resource_to_dict(res: Any) -> dict[str, Any]:
    return {
        "uri": getattr(res, "uri", None) or str(getattr(res, "uri", "")),
        "name": getattr(res, "name", None),
        "description": getattr(res, "description", None),
        "mimeType": getattr(res, "mimeType", None) or getattr(res, "mime_type", None),
    }


def _prompt_to_dict(p: Any) -> dict[str, Any]:
    return {
        "name": p.name,
        "description": getattr(p, "description", None),
        "arguments": [
            a.model_dump(exclude_none=True) if hasattr(a, "model_dump") else a
            for a in (getattr(p, "arguments", None) or [])
        ],
    }


async def _list_all_tools(client: Client) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = []
    cursor = None
    for _ in range(50):  # pagination bound
        result = await client.list_tools(cursor=cursor) if cursor else await client.list_tools()
        batch = getattr(result, "tools", None) or []
        tools.extend(_tool_to_dict(t) for t in batch)
        cursor = getattr(result, "next_cursor", None) or getattr(result, "nextCursor", None)
        if not cursor:
            break
    return tools


async def _list_all_resources(client: Client) -> list[dict[str, Any]]:
    try:
        caps = client.server_capabilities
        if caps and getattr(caps, "resources", None) is None:
            return []
    except Exception:  # noqa: BLE001
        pass
    out: list[dict[str, Any]] = []
    cursor = None
    try:
        for _ in range(50):
            result = await client.list_resources(cursor=cursor) if cursor else await client.list_resources()
            batch = getattr(result, "resources", None) or []
            out.extend(_resource_to_dict(r) for r in batch)
            cursor = getattr(result, "next_cursor", None)
            if not cursor:
                break
    except Exception as exc:  # noqa: BLE001
        log.debug("list_resources skipped: %s", exc)
    return out


async def _list_all_prompts(client: Client) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    cursor = None
    try:
        for _ in range(50):
            result = await client.list_prompts(cursor=cursor) if cursor else await client.list_prompts()
            batch = getattr(result, "prompts", None) or []
            out.extend(_prompt_to_dict(p) for p in batch)
            cursor = getattr(result, "next_cursor", None)
            if not cursor:
                break
    except Exception as exc:  # noqa: BLE001
        log.debug("list_prompts skipped: %s", exc)
    return out


async def _with_client(config: dict[str, Any], transport: str, fn):
    """Open a Client for config, run fn(client), close."""
    t = (transport or config.get("transport") or "stdio").lower()
    timeout = float(config.get("timeout") or 60)

    if t in {"memory", "fixture", "inprocess"}:
        fixture = str(config.get("fixture") or "echo")
        server = get_fixture(fixture)
        async with Client(server, read_timeout_seconds=timeout) as client:
            return await fn(client)

    if t in {"http", "streamable_http", "streamable-http"}:
        from ai_hub_mcp_manager.secure_http import authorize_mcp_url, build_mcp_async_client

        dest = authorize_mcp_url(str(config.get("url") or ""), config=config)
        url = dest.url
        headers = config.get("headers") if isinstance(config.get("headers"), dict) else {}
        # Never put tokens in query; Authorization header only
        auth_header = config.get("authorization") or config.get("auth_header")
        hdrs = {str(k): str(v) for k, v in headers.items() if str(k).lower() != "authorization"}
        if auth_header:
            hdrs["Authorization"] = str(auth_header)
        async with build_mcp_async_client(config=config, headers=hdrs or None) as http_client:
            transport_cm = streamable_http_client(url, http_client=http_client)
            async with Client(transport_cm, read_timeout_seconds=timeout) as client:
                return await fn(client)

    if t == "sse":
        from ai_hub_mcp_manager.secure_http import authorize_mcp_url, build_mcp_async_client

        dest = authorize_mcp_url(str(config.get("url") or ""), config=config)
        url = dest.url
        headers = config.get("headers") if isinstance(config.get("headers"), dict) else {}
        auth_header = config.get("authorization") or config.get("auth_header")
        hdrs = {str(k): str(v) for k, v in (headers or {}).items() if str(k).lower() != "authorization"}
        if auth_header:
            hdrs["Authorization"] = str(auth_header)

        def _sse_factory(
            headers: dict | None = None,
            timeout: httpx2.Timeout | None = None,
            auth=None,
        ) -> httpx2.AsyncClient:
            # Pin-IP transport + no redirects; config closed over from outer scope
            return build_mcp_async_client(config=config, headers=dict(headers or hdrs))

        async with Client(
            sse_client(
                url,
                headers=hdrs or None,
                timeout=min(timeout, 30.0),
                sse_read_timeout=max(timeout, 300.0),
                httpx_client_factory=_sse_factory,
            ),
            read_timeout_seconds=timeout,
        ) as client:
            return await fn(client)

    if t == "stdio":
        if not config.get("enabled_runtime"):
            raise McpRuntimeError(
                "mcp_runtime_not_enabled",
                "Set config.enabled_runtime=true and command/args for STDIO",
            )
        # Isolation boundary: never bare-host launch in production (allowlist ≠ sandbox).
        audit_ctx = config.get("_sandbox_audit") if isinstance(config.get("_sandbox_audit"), dict) else {}
        plan = prepare_stdio_launch(
            config,
            hub_id=audit_ctx.get("hub_id"),
            tenant_id=audit_ctx.get("tenant_id"),
            project_id=audit_ctx.get("project_id"),
            actor_id=audit_ctx.get("actor_id"),
            tool=audit_ctx.get("tool"),
            trace_id=audit_ctx.get("trace_id"),
            server_id=audit_ctx.get("server_id"),
        )
        # Stash for callers / invoke result enrichment
        config["_sandbox_plan_meta"] = sandbox_audit_metadata(plan)
        wall = min(timeout, float(plan.limits.wall_clock_seconds or timeout))
        params = StdioServerParameters(
            command=plan.command,
            args=list(plan.args),
            env=dict(plan.env),
        )
        try:
            async with Client(params, read_timeout_seconds=wall) as client:
                return await fn(client)
        finally:
            cleanup_stdio_launch(plan)

    raise McpRuntimeError("unsupported_transport", f"transport {t!r} not supported")


def _bound_tool_response(payload: dict[str, Any], *, max_bytes: int) -> dict[str, Any]:
    """Truncate oversized tool payloads (stdout/response bound)."""
    raw = json.dumps(payload, default=str)
    if len(raw.encode("utf-8")) <= max_bytes:
        return payload
    out = dict(payload)
    content = out.get("content")
    if isinstance(content, list):
        out["content"] = content[:1]
        if content:
            block = dict(content[0]) if isinstance(content[0], dict) else {"type": "text", "text": str(content[0])}
            text = str(block.get("text") or "")[: max(0, max_bytes // 2)]
            block["text"] = text + "…[truncated]"
            out["content"] = [block]
    out["structured_content"] = None
    out["truncated"] = True
    out["truncate_reason"] = "tool_response_bytes"
    return out


async def discover_async(config: dict[str, Any], transport: str) -> DiscoverResult:
    async def _run(client: Client) -> DiscoverResult:
        tools = await _list_all_tools(client)
        resources = await _list_all_resources(client)
        prompts = await _list_all_prompts(client)
        info = client.server_info
        caps = client.server_capabilities
        return DiscoverResult(
            protocol_version=str(client.protocol_version) if client.protocol_version else None,
            server_info=info.model_dump(exclude_none=True) if hasattr(info, "model_dump") else {},
            capabilities=caps.model_dump(exclude_none=True) if hasattr(caps, "model_dump") else {},
            tools=tools,
            resources=resources,
            prompts=prompts,
        )

    return await _with_client(config, transport, _run)


async def call_tool_async(
    config: dict[str, Any],
    transport: str,
    tool: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    limits = limits_from_config(config) if (transport or "").lower() == "stdio" else DEFAULT_LIMITS

    async def _run(client: Client) -> dict[str, Any]:
        result = await client.call_tool(tool, arguments or {})
        content = []
        for block in getattr(result, "content", None) or []:
            if hasattr(block, "model_dump"):
                content.append(block.model_dump(exclude_none=True))
            else:
                content.append({"type": getattr(block, "type", "text"), "text": getattr(block, "text", str(block))})
        structured = getattr(result, "structured_content", None)
        is_error = bool(getattr(result, "is_error", False))
        payload = {
            "ok": not is_error,
            "status": "error" if is_error else "ok",
            "runtime": "mcp_sdk",
            "tool": tool,
            "content": content,
            "structured_content": structured,
            "is_error": is_error,
            "protocol_version": str(client.protocol_version) if client.protocol_version else None,
        }
        if isinstance(config.get("_sandbox_plan_meta"), dict):
            payload["sandbox"] = dict(config["_sandbox_plan_meta"])
        return _bound_tool_response(payload, max_bytes=int(limits.tool_response_bytes))

    try:
        return await _with_client(config, transport, _run)
    except McpRuntimeError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise McpRuntimeError("mcp_call_failed", str(exc)[:500], retryable=True) from exc


def discover_sync(config: dict[str, Any], transport: str) -> DiscoverResult:
    return asyncio.run(discover_async(config, transport))


def call_tool_sync(
    config: dict[str, Any],
    transport: str,
    tool: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return asyncio.run(call_tool_async(config, transport, tool, arguments))
