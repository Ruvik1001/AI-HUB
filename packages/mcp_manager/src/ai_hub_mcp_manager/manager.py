"""Hub MCP manager: grants, discovery, SDK runtime, chat tool projection."""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass
from typing import Any

from ai_hub_core.audit import write_audit
from ai_hub_core.models import McpGrant, McpServer
from ai_hub_core.tool_registry import (
    RiskClass,
    ToolKind,
    ToolSpec,
    infer_mcp_risk,
    mcp_tool_id,
    parse_mcp_tool_id,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_mcp_manager.errors import McpInvokeDenied, McpRuntimeError
from ai_hub_mcp_manager.sdk_runtime import call_tool_async, discover_async

BUILTIN_TEMPLATES = [
    {
        "name": "echo-fixture",
        "transport": "memory",
        "config": {"fixture": "echo", "enabled_runtime": True},
        "description": "In-process echo server (tests / local demo)",
    },
    {
        "name": "filesystem",
        "transport": "stdio",
        "config": {
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-filesystem"],
            "enabled_runtime": False,
        },
    },
    {
        "name": "git",
        "transport": "stdio",
        "config": {"command": "uvx", "args": ["mcp-server-git"], "enabled_runtime": False},
    },
    {
        "name": "fetch",
        "transport": "stdio",
        "config": {"command": "uvx", "args": ["mcp-server-fetch"], "enabled_runtime": False},
    },
]


@dataclass
class InvokeResult:
    ok: bool
    output: dict
    audited: bool = True


def _redact_args(arguments: dict | None) -> dict:
    out: dict[str, Any] = {}
    for k, v in (arguments or {}).items():
        key = str(k).lower()
        if any(s in key for s in ("token", "secret", "password", "authorization", "api_key")):
            out[k] = "[redacted]"
        else:
            s = v if isinstance(v, (str, int, float, bool)) or v is None else str(v)
            if isinstance(s, str) and len(s) > 200:
                s = s[:200] + "…"
            out[k] = s
    return out


class McpManager:
    def __init__(self, session: AsyncSession, hub_id: str):
        self.session = session
        self.hub_id = hub_id

    def catalog_templates(self) -> list[dict]:
        return list(BUILTIN_TEMPLATES)

    async def list_servers(self, *, include_disabled: bool = False) -> list[McpServer]:
        q = select(McpServer).where(McpServer.hub_id == self.hub_id)
        if not include_disabled:
            q = q.where(McpServer.enabled.is_(True))
        result = await self.session.execute(q)
        return list(result.scalars().all())

    async def get_server(self, server_id: uuid.UUID) -> McpServer | None:
        server = await self.session.get(McpServer, server_id)
        if not server or server.hub_id != self.hub_id:
            return None
        return server

    async def register_server(self, name: str, transport: str, config: dict) -> McpServer:
        cfg = dict(config or {})
        t = (transport or "stdio").lower()
        if t in {"memory", "fixture", "inprocess"}:
            cfg.setdefault("enabled_runtime", True)
            cfg.setdefault("fixture", "echo")
            t = "memory"
        server = McpServer(hub_id=self.hub_id, name=name, transport=t, config=cfg)
        self.session.add(server)
        await self.session.flush()
        return server

    async def update_server(
        self,
        server_id: uuid.UUID,
        *,
        enabled: bool | None = None,
        config: dict | None = None,
        name: str | None = None,
    ) -> McpServer:
        server = await self.get_server(server_id)
        if not server:
            raise LookupError("server_not_found")
        if enabled is not None:
            server.enabled = enabled
        if name:
            server.name = name
        if config is not None:
            merged = dict(server.config or {})
            merged.update(config)
            # Never echo secrets back into config from blank UI fields
            server.config = merged
        await self.session.flush()
        return server

    async def delete_server(self, server_id: uuid.UUID) -> None:
        server = await self.get_server(server_id)
        if not server:
            return
        grants = await self.session.execute(
            select(McpGrant).where(McpGrant.hub_id == self.hub_id, McpGrant.server_id == server_id)
        )
        for g in grants.scalars().all():
            await self.session.delete(g)
        await self.session.delete(server)
        await self.session.flush()

    async def set_grant(
        self,
        server_id: uuid.UUID,
        *,
        role: str | None = None,
        user_id: uuid.UUID | None = None,
        project_id: uuid.UUID | None = None,
        tool_allow: list[str] | None = None,
        tool_deny: list[str] | None = None,
    ) -> McpGrant:
        grant = McpGrant(
            hub_id=self.hub_id,
            server_id=server_id,
            role=role,
            user_id=user_id,
            tool_allow=tool_allow or [],
            tool_deny=tool_deny or [],
        )
        # project_id column added in migration — set if present
        if project_id is not None and hasattr(grant, "project_id"):
            grant.project_id = project_id  # type: ignore[attr-defined]
        self.session.add(grant)
        await self.session.flush()
        return grant

    async def _grants_for(self, server_id: uuid.UUID) -> list[McpGrant]:
        result = await self.session.execute(
            select(McpGrant).where(McpGrant.hub_id == self.hub_id, McpGrant.server_id == server_id)
        )
        return list(result.scalars().all())

    def _grant_matches(self, g: McpGrant, *, role: str, user_id: uuid.UUID) -> bool:
        if g.user_id and g.user_id != user_id:
            return False
        if g.role and g.role != role:
            return False
        return True

    async def tool_allowed(
        self,
        server_id: uuid.UUID,
        tool: str,
        *,
        role: str,
        user_id: uuid.UUID,
    ) -> bool:
        """Deny-by-default; any matching deny overrides allow."""
        grants = await self._grants_for(server_id)
        matching = [g for g in grants if self._grant_matches(g, role=role, user_id=user_id)]
        if not matching:
            return False
        bare = tool
        for g in matching:
            deny = g.tool_deny or []
            if "*" in deny or tool in deny or bare in deny:
                return False
        for g in matching:
            allow = g.tool_allow or []
            if "*" in allow or tool in allow or bare in allow:
                return True
        return False

    async def discover(self, server_id: uuid.UUID, *, user_id: uuid.UUID | None = None) -> dict[str, Any]:
        server = await self.get_server(server_id)
        if not server:
            raise LookupError("server_not_found")
        cfg = dict(server.config or {})
        t0 = time.perf_counter()
        try:
            result = await discover_async(cfg, server.transport)
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            health = {
                "status": "ready",
                "protocol_version": result.protocol_version,
                "server_info": result.server_info,
                "capabilities": result.capabilities,
                "tool_count": len(result.tools),
                "latency_ms": elapsed_ms,
                "error": None,
            }
            cfg["_discovered_tools"] = result.tools
            cfg["_discovered_resources"] = result.resources
            cfg["_discovered_prompts"] = result.prompts
            cfg["_health"] = health
            server.config = cfg
            await self.session.flush()
            if user_id:
                await write_audit(
                    self.session,
                    hub_id=self.hub_id,
                    user_id=user_id,
                    action="mcp.discover",
                    resource=str(server_id),
                    details={"tool_count": len(result.tools), "latency_ms": elapsed_ms},
                )
            return {
                "ok": True,
                "server_id": str(server_id),
                "health": health,
                "tools": result.tools,
                "resources": result.resources,
                "prompts": result.prompts,
            }
        except McpRuntimeError as exc:
            health = {
                "status": "failed",
                "error": exc.error.code,
                "message": exc.error.message,
            }
            cfg["_health"] = health
            server.config = cfg
            await self.session.flush()
            return {"ok": False, "server_id": str(server_id), "health": health, **exc.error.to_dict()}

    async def invoke(
        self,
        *,
        server_id: uuid.UUID,
        tool: str,
        arguments: dict,
        user_id: uuid.UUID,
        role: str,
    ) -> InvokeResult:
        allowed = await self.tool_allowed(server_id, tool, role=role, user_id=user_id)
        if not allowed:
            await write_audit(
                self.session,
                hub_id=self.hub_id,
                user_id=user_id,
                action="mcp.deny",
                resource=str(server_id),
                details={"tool": tool, "args": _redact_args(arguments)},
            )
            raise McpInvokeDenied(f"Tool {tool} denied")

        server = await self.get_server(server_id)
        if not server or not server.enabled:
            raise McpInvokeDenied("server_disabled")
        cfg = dict(server.config or {})
        t = (server.transport or "stdio").lower()

        # Backward compatible: stdio without enabled_runtime stays honest unimplemented
        if t == "stdio" and not cfg.get("enabled_runtime"):
            output = {
                "tool": tool,
                "status": "unimplemented",
                "runtime": "disabled",
                "error": "mcp_runtime_not_enabled",
                "hint": "Set config.enabled_runtime=true and command/args, or use transport=memory",
            }
            await write_audit(
                self.session,
                hub_id=self.hub_id,
                user_id=user_id,
                action="mcp.invoke.stub",
                resource=str(server_id),
                details={"tool": tool, "status": "unimplemented"},
            )
            return InvokeResult(ok=False, output=output)

        t0 = time.perf_counter()
        try:
            output = await call_tool_async(cfg, t, tool, arguments if isinstance(arguments, dict) else {})
        except McpRuntimeError as exc:
            output = exc.error.to_dict()
            output["tool"] = tool
            output["runtime"] = "mcp_sdk"
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        output["duration_ms"] = elapsed_ms
        await write_audit(
            self.session,
            hub_id=self.hub_id,
            user_id=user_id,
            action="mcp.invoke" if output.get("status") == "ok" else "mcp.invoke.error",
            resource=str(server_id),
            details={
                "tool": tool,
                "status": output.get("status"),
                "duration_ms": elapsed_ms,
                "args": _redact_args(arguments),
            },
        )
        return InvokeResult(ok=bool(output.get("status") == "ok" or output.get("ok")), output=output)

    async def invoke_namespaced(
        self,
        *,
        tool_id: str,
        arguments: dict,
        user_id: uuid.UUID,
        role: str,
    ) -> InvokeResult:
        parsed = parse_mcp_tool_id(tool_id)
        if not parsed:
            raise McpInvokeDenied("invalid_mcp_tool_id")
        server_slug, tool_name = parsed
        servers = await self.list_servers(include_disabled=False)
        server = next((s for s in servers if _slug_name(s.name) == server_slug), None)
        if not server:
            raise McpInvokeDenied("mcp_server_not_found")
        # Prefer original tool name from discovery cache
        discovered = (server.config or {}).get("_discovered_tools") or []
        real_name = tool_name
        for t in discovered:
            if isinstance(t, dict) and _slug_name(str(t.get("name") or "")) == tool_name:
                real_name = str(t["name"])
                break
        return await self.invoke(
            server_id=server.id,
            tool=real_name,
            arguments=arguments,
            user_id=user_id,
            role=role,
        )

    async def tool_specs_for_user(
        self,
        *,
        user_id: uuid.UUID,
        role: str,
        query: str | None = None,
        limit: int = 32,
    ) -> list[ToolSpec]:
        """Granted MCP tools as ToolSpec list for ModelRouter (lazy / filtered)."""
        limit = max(1, min(int(limit), 64))
        q = (query or "").strip().lower()
        specs: list[ToolSpec] = []
        servers = await self.list_servers(include_disabled=False)
        for server in servers:
            cfg = dict(server.config or {})
            tools = cfg.get("_discovered_tools")
            if not tools:
                # Auto-discover memory fixtures; skip heavy stdio unless already discovered
                if (server.transport or "").lower() in {"memory", "fixture", "inprocess"} or cfg.get(
                    "auto_discover"
                ):
                    await self.discover(server.id, user_id=user_id)
                    cfg = dict(server.config or {})
                    tools = cfg.get("_discovered_tools") or []
                else:
                    continue
            for t in tools:
                if not isinstance(t, dict):
                    continue
                name = str(t.get("name") or "")
                if not name:
                    continue
                if not await self.tool_allowed(server.id, name, role=role, user_id=user_id):
                    continue
                tid = mcp_tool_id(server.name, name)
                desc = str(t.get("description") or name)
                if q and q not in tid.lower() and q not in desc.lower() and q not in name.lower():
                    continue
                risk = infer_mcp_risk(name, t.get("annotations") if isinstance(t.get("annotations"), dict) else {})
                specs.append(
                    ToolSpec(
                        id=tid,
                        display_name=f"{server.name}/{name}",
                        description=f"[MCP:{server.name}] {desc}"[:500],
                        kind=ToolKind.MCP,
                        input_schema=t.get("input_schema")
                        if isinstance(t.get("input_schema"), dict)
                        else {"type": "object", "properties": {}},
                        output_schema=t.get("output_schema")
                        if isinstance(t.get("output_schema"), dict)
                        else None,
                        provider="mcp",
                        server_id=str(server.id),
                        server_name=server.name,
                        transport=server.transport,
                        execution_location="mcp_subprocess",
                        risk=risk,
                        requires_approval=risk
                        in {
                            RiskClass.EXECUTE,
                            RiskClass.EXTERNAL_SEND,
                            RiskClass.PRODUCTION_CHANGE,
                        },
                        timeout_seconds=float(cfg.get("timeout") or 60),
                        meta={"bare_name": name},
                    )
                )
                if len(specs) >= limit:
                    return specs
        return specs


def _slug_name(name: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "_", (name or "").lower()).strip("_")[:64] or "unnamed"
