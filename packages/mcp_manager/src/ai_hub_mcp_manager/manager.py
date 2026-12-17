from __future__ import annotations

import uuid
from dataclasses import dataclass

from ai_hub_core.audit import write_audit
from ai_hub_core.models import McpGrant, McpServer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


class McpInvokeDenied(PermissionError):
    pass


BUILTIN_TEMPLATES = [
    {
        "name": "filesystem",
        "transport": "stdio",
        "config": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem"]},
    },
    {
        "name": "git",
        "transport": "stdio",
        "config": {"command": "uvx", "args": ["mcp-server-git"]},
    },
    {
        "name": "fetch",
        "transport": "stdio",
        "config": {"command": "uvx", "args": ["mcp-server-fetch"]},
    },
]


@dataclass
class InvokeResult:
    ok: bool
    output: dict
    audited: bool = True


class McpManager:
    def __init__(self, session: AsyncSession, hub_id: str):
        self.session = session
        self.hub_id = hub_id

    def catalog_templates(self) -> list[dict]:
        return list(BUILTIN_TEMPLATES)

    async def list_servers(self) -> list[McpServer]:
        result = await self.session.execute(
            select(McpServer).where(McpServer.hub_id == self.hub_id, McpServer.enabled.is_(True))
        )
        return list(result.scalars().all())

    async def register_server(self, name: str, transport: str, config: dict) -> McpServer:
        server = McpServer(hub_id=self.hub_id, name=name, transport=transport, config=config)
        self.session.add(server)
        await self.session.flush()
        return server

    async def set_grant(
        self,
        server_id: uuid.UUID,
        *,
        role: str | None = None,
        user_id: uuid.UUID | None = None,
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
        self.session.add(grant)
        await self.session.flush()
        return grant

    async def _allowed(self, server_id: uuid.UUID, tool: str, role: str, user_id: uuid.UUID) -> bool:
        result = await self.session.execute(
            select(McpGrant).where(McpGrant.hub_id == self.hub_id, McpGrant.server_id == server_id)
        )
        grants = list(result.scalars().all())
        if not grants:
            return False
        for g in grants:
            if g.user_id and g.user_id != user_id:
                continue
            if g.role and g.role != role:
                continue
            if tool in (g.tool_deny or []):
                return False
            allow = g.tool_allow or []
            if allow and tool not in allow and "*" not in allow:
                continue
            return True
        return False

    async def invoke(
        self,
        *,
        server_id: uuid.UUID,
        tool: str,
        arguments: dict,
        user_id: uuid.UUID,
        role: str,
    ) -> InvokeResult:
        allowed = await self._allowed(server_id, tool, role, user_id)
        if not allowed:
            await write_audit(
                self.session,
                hub_id=self.hub_id,
                user_id=user_id,
                action="mcp.deny",
                resource=str(server_id),
                details={"tool": tool},
            )
            raise McpInvokeDenied(f"Tool {tool} denied")
        server = await self.session.get(McpServer, server_id)
        cfg = dict((server.config if server else {}) or {})
        output = await self._invoke_runtime(tool=tool, arguments=arguments, config=cfg)
        await write_audit(
            self.session,
            hub_id=self.hub_id,
            user_id=user_id,
            action="mcp.invoke" if output.get("status") == "ok" else "mcp.invoke.stub",
            resource=str(server_id),
            details={"tool": tool, "status": output.get("status")},
        )
        return InvokeResult(ok=bool(output.get("status") == "ok"), output=output)

    async def _invoke_runtime(self, *, tool: str, arguments: dict, config: dict) -> dict:
        """Attempt MCP SDK; otherwise return honest unimplemented (not a fake success)."""
        try:
            import mcp  # noqa: F401
        except ImportError:
            return {
                "tool": tool,
                "echo": arguments,
                "status": "unimplemented",
                "runtime": "stub",
                "error": "mcp_sdk_not_installed",
                "hint": "pip/uv add mcp and configure stdio server",
            }
        # SDK present — still require explicit enable until transport wiring is complete.
        if not config.get("enabled_runtime"):
            return {
                "tool": tool,
                "echo": arguments,
                "status": "unimplemented",
                "runtime": "mcp_sdk_present",
                "error": "mcp_runtime_not_enabled",
                "hint": "Set server config.enabled_runtime=true after transport QA",
            }
        return {
            "tool": tool,
            "status": "unimplemented",
            "runtime": "mcp_sdk_present",
            "error": "mcp_stdio_transport_pending",
            "config_keys": sorted(config.keys()),
        }
