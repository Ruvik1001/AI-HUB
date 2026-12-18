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

from contextlib import AsyncExitStack, asynccontextmanager

from ai_hub_mcp_manager.errors import McpRuntimeError
from ai_hub_mcp_manager.fixtures import get_fixture
from ai_hub_mcp_manager.runtime.cancel import check_cancelled
from ai_hub_mcp_manager.runtime.cache import discovery_fingerprint
from ai_hub_mcp_manager.runtime.schema_ops import sanitize_tool_output, validate_tool_arguments
from ai_hub_mcp_manager.runtime.session_pool import (
    OpenedSession,
    get_session_pool,
    resolve_pool_key,
    session_reuse_enabled,
)
from ai_hub_mcp_manager.runtime.timeouts import TimeoutBudget, timeouts_from_config
from ai_hub_mcp_manager.sandbox.contracts import DEFAULT_LIMITS, limits_from_config
from ai_hub_mcp_manager.sandbox.resolve import (
    cleanup_stdio_launch,
    prepare_stdio_launch,
    sandbox_audit_metadata,
)
from ai_hub_mcp_manager.taxonomy import ErrorCategory, classify_exception

log = logging.getLogger(__name__)

# Official SDK pin (do not bump blindly — see docs/integrations/MCP_OPERATIONS.md).
MCP_SDK_VERSION = "2.3.0"
# Legacy SSE transport — kept for existing remote servers only; prefer Streamable HTTP.
SSE_COMPAT_TRANSPORT = "sse"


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


def _http_headers(config: dict[str, Any]) -> dict[str, str]:
    headers = config.get("headers") if isinstance(config.get("headers"), dict) else {}
    auth_header = config.get("authorization") or config.get("auth_header")
    hdrs = {str(k): str(v) for k, v in (headers or {}).items() if str(k).lower() != "authorization"}
    if auth_header:
        hdrs["Authorization"] = str(auth_header)
    return hdrs


async def _open_transport_session(config: dict[str, Any], transport: str) -> OpenedSession:
    """Build an async context manager that yields a connected Client + optional cleanup."""
    check_cancelled(config)
    t = (transport or config.get("transport") or "stdio").lower()
    budget = timeouts_from_config(config)
    read_timeout = budget.client_read_timeout()

    if t in {"memory", "fixture", "inprocess"}:
        fixture = str(config.get("fixture") or "echo")
        server = get_fixture(fixture)
        return OpenedSession(client_cm=Client(server, read_timeout_seconds=read_timeout))

    if t in {"http", "streamable_http", "streamable-http"}:
        from ai_hub_mcp_manager.secure_http import authorize_mcp_url, build_mcp_async_client

        dest = authorize_mcp_url(str(config.get("url") or ""), config=config)
        url = dest.url
        hdrs = _http_headers(config)
        max_sse = config.get("max_sse_event_size")
        if max_sse is None:
            max_sse = int(limits_from_config(config).tool_response_bytes)

        @asynccontextmanager
        async def _http_client_cm():
            async with AsyncExitStack() as stack:
                http_client = await stack.enter_async_context(
                    build_mcp_async_client(config=config, headers=hdrs or None)
                )
                transport_cm = streamable_http_client(
                    url,
                    http_client=http_client,
                    max_sse_event_size=max_sse,
                )
                client = await stack.enter_async_context(
                    Client(transport_cm, read_timeout_seconds=read_timeout)
                )
                yield client

        return OpenedSession(client_cm=_http_client_cm(), meta={"url": url, "pinned": dest.pinned_ip})

    if t == SSE_COMPAT_TRANSPORT:
        from ai_hub_mcp_manager.secure_http import authorize_mcp_url, build_mcp_async_client

        log.warning(
            "mcp_sse_compat_transport",
            extra={"note": "prefer streamable_http; SSE retained for legacy remote servers only"},
        )
        dest = authorize_mcp_url(str(config.get("url") or ""), config=config)
        url = dest.url
        hdrs = _http_headers(config)

        def _sse_factory(
            headers: dict | None = None,
            timeout: httpx2.Timeout | None = None,
            auth=None,
        ) -> httpx2.AsyncClient:
            return build_mcp_async_client(config=config, headers=dict(headers or hdrs))

        return OpenedSession(
            client_cm=Client(
                sse_client(
                    url,
                    headers=hdrs or None,
                    timeout=min(budget.connect_seconds, 30.0),
                    sse_read_timeout=max(budget.read_seconds, 300.0),
                    httpx_client_factory=_sse_factory,
                ),
                read_timeout_seconds=read_timeout,
            ),
            meta={"url": url, "compat": "sse"},
        )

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
        return OpenedSession(
            client_cm=Client(params, read_timeout_seconds=wall),
            cleanup=lambda: cleanup_stdio_launch(plan),
            meta=sandbox_audit_metadata(plan),
        )

    raise McpRuntimeError("unsupported_transport", f"transport {t!r} not supported")


async def _with_client(config: dict[str, Any], transport: str, fn):
    """Run fn(client) on a pooled or one-shot MCP Client session."""
    check_cancelled(config)
    t = (transport or config.get("transport") or "stdio").lower()
    # SSE: one-shot only (legacy long-poll; avoid leaked event streams in the pool).
    reuse = session_reuse_enabled(config) and t != SSE_COMPAT_TRANSPORT
    key = resolve_pool_key(config, t) if reuse else None
    fingerprint = discovery_fingerprint(config, t)

    if key:
        pool = get_session_pool()
        idle = float(config.get("session_idle_seconds") or pool.idle_ttl_seconds)
        pool.idle_ttl_seconds = max(5.0, idle)
        if "session_ping" in config:
            pool.ping_before_reuse = bool(config.get("session_ping"))

        async def _open() -> OpenedSession:
            return await _open_transport_session(config, t)

        last_exc: Exception | None = None
        for attempt in range(2):
            session = await pool.acquire(
                key=key,
                fingerprint=fingerprint,
                transport=t,
                open_fn=_open,
            )
            if isinstance(session.meta, dict) and session.meta:
                config["_sandbox_plan_meta"] = {
                    **(config.get("_sandbox_plan_meta") or {}),
                    **{k: v for k, v in session.meta.items() if not str(k).startswith("_")},
                    "session_reused": session.use_count > 1,
                    "pool_key": key,
                }
            try:
                check_cancelled(config)
                if session.use_count > 1:
                    try:
                        await pool.ensure_healthy(session)
                    except McpRuntimeError:
                        await pool.invalidate(key)
                        if attempt == 0:
                            continue
                        raise
                check_cancelled(config)
                return await pool.run(session, fn)
            except McpRuntimeError as exc:
                # Only drop the pooled session on transport/server failure — not policy/schema.
                if exc.error.category in {
                    ErrorCategory.NETWORK,
                    ErrorCategory.SERVER,
                    ErrorCategory.TIMEOUT,
                    ErrorCategory.CANCELLED,
                }:
                    await pool.mark_broken(key)
                    await pool.invalidate(key)
                raise
            except Exception as exc:
                await pool.mark_broken(key)
                last_exc = exc
                if attempt == 0:
                    await pool.invalidate(key)
                    continue
                raise
        if last_exc:
            raise last_exc
        raise McpRuntimeError("mcp_session_unhealthy", "unable to acquire healthy MCP session")

    # One-shot path (no pool key, reuse disabled, or SSE compat).
    opened = await _open_transport_session(config, t)
    try:
        async with opened.client_cm as client:
            check_cancelled(config)
            return await fn(client)
    finally:
        if opened.cleanup:
            opened.cleanup()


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
    raw_max = None
    if isinstance(config.get("sandbox"), dict):
        lim = (config.get("sandbox") or {}).get("limits")
        if isinstance(lim, dict) and lim.get("tool_response_bytes") is not None:
            raw_max = lim.get("tool_response_bytes")
    if raw_max is None:
        raw_max = getattr(limits, "tool_response_bytes", None)
    max_bytes = int(raw_max if raw_max is not None else DEFAULT_LIMITS.tool_response_bytes)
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
