"""MCP client runtime backed by official Python SDK (pinned v2.3.0)."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

import httpx2
from mcp import Client, StdioServerParameters
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamable_http_client

from ai_hub_mcp_manager.errors import McpRuntimeError
from ai_hub_mcp_manager.fixtures import get_fixture
from ai_hub_mcp_manager.runtime.cancel import check_cancelled
from ai_hub_mcp_manager.runtime.schema_ops import sanitize_tool_output, validate_tool_arguments
from ai_hub_mcp_manager.runtime.timeouts import TimeoutBudget, timeouts_from_config
from ai_hub_mcp_manager.sandbox.contracts import DEFAULT_LIMITS, limits_from_config
from ai_hub_mcp_manager.sandbox.resolve import (
    cleanup_stdio_launch,
    prepare_stdio_launch,
    sandbox_audit_metadata,
)
from ai_hub_mcp_manager.taxonomy import classify_exception

log = logging.getLogger(__name__)

# Official SDK pin (do not bump blindly — see docs/integrations/MCP_OPERATIONS.md).
MCP_SDK_VERSION = "2.3.0"


@dataclass
class DiscoverResult:
    protocol_version: str | None
    server_info: dict[str, Any]
    capabilities: dict[str, Any]
    tools: list[dict[str, Any]] = field(default_factory=list)
    resources: list[dict[str, Any]] = field(default_factory=list)
    prompts: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, str]] = field(default_factory=list)
    degraded: bool = False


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


async def _list_all_tools(client: Client, *, budget: TimeoutBudget) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = []
    cursor = None

    async def _once() -> Any:
        return await client.list_tools(cursor=cursor) if cursor else await client.list_tools()

    for _ in range(50):
        try:
            result = await asyncio.wait_for(_once(), timeout=budget.list_tools_seconds)
        except TimeoutError as exc:
            raise McpRuntimeError(
                "mcp_list_timeout",
                "list_tools exceeded timeout",
                retryable=True,
            ) from exc
        batch = getattr(result, "tools", None) or []
        tools.extend(_tool_to_dict(t) for t in batch)
        cursor = getattr(result, "next_cursor", None) or getattr(result, "nextCursor", None)
        if not cursor:
            break
    return tools


async def _list_all_resources(
    client: Client, *, budget: TimeoutBudget
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    warnings: list[dict[str, str]] = []
    caps = client.server_capabilities
    has_resources = bool(caps and getattr(caps, "resources", None) is not None)
    if not has_resources:
        return [], warnings
    out: list[dict[str, Any]] = []
    cursor = None
    try:
        for _ in range(50):
            result = await asyncio.wait_for(
                client.list_resources(cursor=cursor) if cursor else client.list_resources(),
                timeout=budget.list_tools_seconds,
            )
            batch = getattr(result, "resources", None) or []
            out.extend(_resource_to_dict(r) for r in batch)
            cursor = getattr(result, "next_cursor", None)
            if not cursor:
                break
    except Exception as exc:  # noqa: BLE001 — surface as degraded warning, do not silent-empty without status
        code, _, _ = classify_exception(exc)
        warnings.append({"code": code, "message": f"list_resources failed: {exc}"[:200]})
        log.warning("mcp_list_resources_failed", extra={"error": type(exc).__name__, "code": code})
    return out, warnings


async def _list_all_prompts(
    client: Client, *, budget: TimeoutBudget
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    warnings: list[dict[str, str]] = []
    caps = client.server_capabilities
    has_prompts = bool(caps and getattr(caps, "prompts", None) is not None)
    if not has_prompts:
        return [], warnings
    out: list[dict[str, Any]] = []
    cursor = None
    try:
        for _ in range(50):
            result = await asyncio.wait_for(
                client.list_prompts(cursor=cursor) if cursor else client.list_prompts(),
                timeout=budget.list_tools_seconds,
            )
            batch = getattr(result, "prompts", None) or []
            out.extend(_prompt_to_dict(p) for p in batch)
            cursor = getattr(result, "next_cursor", None)
            if not cursor:
                break
    except Exception as exc:  # noqa: BLE001
        code, _, _ = classify_exception(exc)
        warnings.append({"code": code, "message": f"list_prompts failed: {exc}"[:200]})
        log.warning("mcp_list_prompts_failed", extra={"error": type(exc).__name__, "code": code})
    return out, warnings


async def _with_client(config: dict[str, Any], transport: str, fn):
    """Open a Client for config, run fn(client), close. Owns session lifecycle."""
    check_cancelled(config)
    t = (transport or config.get("transport") or "stdio").lower()
    budget = timeouts_from_config(config)
    read_timeout = budget.client_read_timeout()

    if t in {"memory", "fixture", "inprocess"}:
        fixture = str(config.get("fixture") or "echo")
        server = get_fixture(fixture)
        async with Client(server, read_timeout_seconds=read_timeout) as client:
            check_cancelled(config)
            return await fn(client)

    if t in {"http", "streamable_http", "streamable-http"}:
        from ai_hub_mcp_manager.secure_http import authorize_mcp_url, build_mcp_async_client

        dest = authorize_mcp_url(str(config.get("url") or ""), config=config)
        url = dest.url
        headers = config.get("headers") if isinstance(config.get("headers"), dict) else {}
        auth_header = config.get("authorization") or config.get("auth_header")
        hdrs = {str(k): str(v) for k, v in headers.items() if str(k).lower() != "authorization"}
        if auth_header:
            hdrs["Authorization"] = str(auth_header)
        max_sse = config.get("max_sse_event_size")
        if max_sse is None:
            max_sse = int(limits_from_config(config).tool_response_bytes)
        async with build_mcp_async_client(config=config, headers=hdrs or None) as http_client:
            transport_cm = streamable_http_client(
                url,
                http_client=http_client,
                max_sse_event_size=max_sse,
            )
            async with Client(transport_cm, read_timeout_seconds=read_timeout) as client:
                check_cancelled(config)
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
            return build_mcp_async_client(config=config, headers=dict(headers or hdrs))

        async with Client(
            sse_client(
                url,
                headers=hdrs or None,
                timeout=min(budget.connect_seconds, 30.0),
                sse_read_timeout=max(budget.read_seconds, 300.0),
                httpx_client_factory=_sse_factory,
            ),
            read_timeout_seconds=read_timeout,
        ) as client:
            check_cancelled(config)
            return await fn(client)

    if t == "stdio":
        if not config.get("enabled_runtime"):
            raise McpRuntimeError(
                "mcp_runtime_not_enabled",
                "Set config.enabled_runtime=true and command/args for STDIO",
            )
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
        config["_sandbox_plan_meta"] = sandbox_audit_metadata(plan)
        wall = min(read_timeout, float(plan.limits.wall_clock_seconds or read_timeout))
        params = StdioServerParameters(
            command=plan.command,
            args=list(plan.args),
            env=dict(plan.env),
        )
        try:
            check_cancelled(config)
            async with Client(params, read_timeout_seconds=wall) as client:
                check_cancelled(config)
                return await fn(client)
        finally:
            cleanup_stdio_launch(plan)

    raise McpRuntimeError("unsupported_transport", f"transport {t!r} not supported")


async def discover_async(config: dict[str, Any], transport: str) -> DiscoverResult:
    budget = timeouts_from_config(config)

    async def _run(client: Client) -> DiscoverResult:
        check_cancelled(config)
        tools = await _list_all_tools(client, budget=budget)
        resources, w_res = await _list_all_resources(client, budget=budget)
        prompts, w_pr = await _list_all_prompts(client, budget=budget)
        warnings = [*w_res, *w_pr]
        info = client.server_info
        caps = client.server_capabilities
        return DiscoverResult(
            protocol_version=str(client.protocol_version) if client.protocol_version else None,
            server_info=info.model_dump(exclude_none=True) if hasattr(info, "model_dump") else {},
            capabilities=caps.model_dump(exclude_none=True) if hasattr(caps, "model_dump") else {},
            tools=tools,
            resources=resources,
            prompts=prompts,
            warnings=warnings,
            degraded=bool(warnings),
        )

    try:
        return await asyncio.wait_for(
            _with_client(config, transport, _run),
            timeout=budget.overall_seconds,
        )
    except TimeoutError as exc:
        raise McpRuntimeError(
            "mcp_timeout",
            "discovery exceeded overall deadline",
            retryable=True,
        ) from exc
    except McpRuntimeError:
        raise
    except Exception as exc:  # noqa: BLE001
        code, cat, retryable = classify_exception(exc)
        raise McpRuntimeError(
            code,
            str(exc)[:500],
            retryable=retryable,
            category=cat,
        ) from exc


async def call_tool_async(
    config: dict[str, Any],
    transport: str,
    tool: str,
    arguments: dict[str, Any],
    *,
    input_schema: dict[str, Any] | None = None,
    idempotent: bool = False,
) -> dict[str, Any]:
    limits = limits_from_config(config) if (transport or "").lower() == "stdio" else DEFAULT_LIMITS
    # HTTP also respects tool_response_bytes from sandbox.limits or default
    max_bytes = int(
        (config.get("sandbox") or {}).get("limits", {}).get("tool_response_bytes")
        if isinstance(config.get("sandbox"), dict)
        else limits.tool_response_bytes
    ) or int(limits.tool_response_bytes)
    budget = timeouts_from_config(config)
    safe_args = validate_tool_arguments(arguments, input_schema)

    async def _run(client: Client) -> dict[str, Any]:
        check_cancelled(config)
        try:
            result = await asyncio.wait_for(
                client.call_tool(tool, safe_args or {}),
                timeout=budget.invoke_seconds,
            )
        except TimeoutError as exc:
            raise McpRuntimeError(
                "mcp_invoke_timeout",
                f"tool {tool!r} exceeded invoke timeout",
                retryable=False,
            ) from exc
        content = []
        for block in getattr(result, "content", None) or []:
            if hasattr(block, "model_dump"):
                content.append(block.model_dump(exclude_none=True))
            else:
                content.append(
                    {"type": getattr(block, "type", "text"), "text": getattr(block, "text", str(block))}
                )
        structured = getattr(result, "structured_content", None)
        is_error = bool(getattr(result, "is_error", False))
        payload = {
            "ok": not is_error,
            "status": "error" if is_error else "ok",
            "runtime": "mcp_sdk",
            "sdk_version": MCP_SDK_VERSION,
            "tool": tool,
            "content": content,
            "structured_content": structured,
            "is_error": is_error,
            "protocol_version": str(client.protocol_version) if client.protocol_version else None,
            "idempotent": idempotent,
        }
        if isinstance(config.get("_sandbox_plan_meta"), dict):
            payload["sandbox"] = dict(config["_sandbox_plan_meta"])
        return sanitize_tool_output(payload, max_bytes=max_bytes)

    # Never auto-retry non-idempotent tool calls (duplicate side effects).
    try:
        return await asyncio.wait_for(
            _with_client(config, transport, _run),
            timeout=budget.overall_seconds,
        )
    except McpRuntimeError:
        raise
    except TimeoutError as exc:
        raise McpRuntimeError(
            "mcp_invoke_timeout",
            "tool call exceeded overall deadline",
            retryable=False,
        ) from exc
    except Exception as exc:  # noqa: BLE001
        code, cat, retryable = classify_exception(exc)
        # Tool side effects: never mark retryable unless explicitly idempotent
        raise McpRuntimeError(
            code,
            str(exc)[:500],
            retryable=bool(idempotent and retryable),
            category=cat,
        ) from exc


def discover_sync(config: dict[str, Any], transport: str) -> DiscoverResult:
    return asyncio.run(discover_async(config, transport))


def call_tool_sync(
    config: dict[str, Any],
    transport: str,
    tool: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return asyncio.run(call_tool_async(config, transport, tool, arguments))
