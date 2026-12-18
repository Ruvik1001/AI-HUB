"""Hub MCP manager: grants, discovery, SDK runtime, chat tool projection."""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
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

from ai_hub_mcp_manager.authz import (
    REASON_ALLOWED,
    REASON_APPROVAL_REQUIRED,
    REASON_SERVER_DISABLED,
    REASON_SERVER_NOT_FOUND,
    SAFE_DENY_MESSAGE,
    AuthzDecision,
    McpAuthzContext,
    evaluate_grants_for_tool,
    strip_scope_spoof_keys,
    validate_grant_subject,
)
from ai_hub_mcp_manager.errors import McpInvokeDenied, McpRuntimeError
from ai_hub_mcp_manager.runtime.cache import (
    DiscoveryCache,
    cache_ttl_seconds,
    discovery_fingerprint,
    grant_epoch,
    invalidate_discovery,
    read_cache,
    write_cache,
)
from ai_hub_mcp_manager.runtime.circuit import circuit_for
from ai_hub_mcp_manager.runtime.lifecycle import LifecycleState, apply_health, state_from_error_code
from ai_hub_mcp_manager.runtime.namespace import estimate_schema_tokens, filter_colliding_specs
from ai_hub_mcp_manager.runtime.retries import RetryPolicy, with_bounded_retry
from ai_hub_mcp_manager.runtime.session_pool import get_session_pool, pool_key
from ai_hub_mcp_manager.sandbox.profiles import ExecutionProfile, resolve_execution_profile
from ai_hub_mcp_manager.sdk_runtime import call_tool_async, discover_async
from ai_hub_mcp_manager.taxonomy import new_correlation_id, operator_log_fields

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
            "args": ["-y", "@modelcontextprotocol/server-filesystem", "/workspace"],
            "enabled_runtime": False,
            "requires_approval": True,
            "sandbox": {
                "runtime": "docker",
                "image": "REPLACE_WITH_PINNED_IMAGE@sha256:REPLACE",
                "inner_command": "npx",
                "network_mode": "none",
                "requires_approval": True,
            },
        },
    },
    {
        "name": "git",
        "transport": "stdio",
        "config": {
            "command": "uvx",
            "args": ["mcp-server-git"],
            "enabled_runtime": False,
            "requires_approval": True,
            "sandbox": {
                "runtime": "docker",
                "image": "REPLACE_WITH_PINNED_IMAGE@sha256:REPLACE",
                "network_mode": "none",
            },
        },
    },
    {
        "name": "fetch",
        "transport": "stdio",
        "config": {
            "command": "uvx",
            "args": ["mcp-server-fetch"],
            "enabled_runtime": False,
            "requires_approval": True,
            "sandbox": {
                "runtime": "docker",
                "image": "REPLACE_WITH_PINNED_IMAGE@sha256:REPLACE",
                "allow_network": True,
                "network_mode": "bridge",
                "network_owner": "platform-ops@example",
                "requires_approval": True,
            },
        },
    },
]


@dataclass
class InvokeResult:
    ok: bool
    output: dict
    audited: bool = True
    decision: AuthzDecision | None = None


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


def _slug_name(name: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "_", (name or "").lower()).strip("_")[:64] or "unnamed"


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
            if enabled is False:
                await get_session_pool().invalidate(
                    pool_key(hub_id=self.hub_id, server_id=str(server_id))
                )
        if name:
            server.name = name
        if config is not None:
            merged = dict(server.config or {})
            merged.update(config)
            # Config change invalidates discovery cache (fingerprint mismatch on next discover).
            merged = invalidate_discovery(merged)
            server.config = merged
            server.status = LifecycleState.UNKNOWN.value
            await get_session_pool().invalidate(
                pool_key(hub_id=self.hub_id, server_id=str(server_id))
            )
        await self.session.flush()
        return server

    async def delete_server(self, server_id: uuid.UUID) -> None:
        server = await self.get_server(server_id)
        if not server:
            return
        await get_session_pool().invalidate(
            pool_key(hub_id=self.hub_id, server_id=str(server_id))
        )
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
        expires_at: datetime | None = None,
        actor_user_id: uuid.UUID | None = None,
    ) -> McpGrant:
        invalid = validate_grant_subject(role=role, user_id=user_id)
        if invalid:
            raise ValueError(invalid)
        server = await self.get_server(server_id)
        if not server:
            raise LookupError("server_not_found")
        grant = McpGrant(
            hub_id=self.hub_id,
            server_id=server_id,
            role=(role.strip().lower() if role else None),
            user_id=user_id,
            project_id=project_id,
            tool_allow=tool_allow or [],
            tool_deny=tool_deny or [],
            expires_at=expires_at,
            revoked_at=None,
        )
        self.session.add(grant)
        # New grant changes authorization surface — bump epoch so cached tool lists re-authorize path refreshes.
        server.config = invalidate_discovery(dict(server.config or {}), bump_grant_epoch=True)
        await self.session.flush()
        if actor_user_id:
            await write_audit(
                self.session,
                hub_id=self.hub_id,
                user_id=actor_user_id,
                action="mcp.grant.create",
                resource=str(grant.id),
                details={
                    "server_id": str(server_id),
                    "role": grant.role,
                    "user_id": str(user_id) if user_id else None,
                    "project_id": str(project_id) if project_id else None,
                    "tool_allow": grant.tool_allow,
                    "tool_deny": grant.tool_deny,
                    "expires_at": expires_at.isoformat() if expires_at else None,
                },
            )
        return grant

    async def list_grants(
        self,
        *,
        server_id: uuid.UUID | None = None,
        include_revoked: bool = False,
    ) -> list[McpGrant]:
        q = select(McpGrant).where(McpGrant.hub_id == self.hub_id)
        if server_id is not None:
            q = q.where(McpGrant.server_id == server_id)
        if not include_revoked:
            q = q.where(McpGrant.revoked_at.is_(None))
        result = await self.session.execute(q)
        return list(result.scalars().all())

    async def get_grant(self, grant_id: uuid.UUID) -> McpGrant | None:
        g = await self.session.get(McpGrant, grant_id)
        if not g or g.hub_id != self.hub_id:
            return None
        return g

    async def revoke_grant(
        self,
        grant_id: uuid.UUID,
        *,
        actor_user_id: uuid.UUID | None = None,
    ) -> McpGrant | None:
        """Soft-revoke. Next execution-time check fails even if tool schema was discovered."""
        g = await self.get_grant(grant_id)
        if not g:
            return None
        if g.revoked_at is None:
            g.revoked_at = datetime.now(timezone.utc)
            server = await self.get_server(g.server_id)
            if server:
                cfg = invalidate_discovery(dict(server.config or {}), bump_grant_epoch=True)
                server.config = cfg
            await self.session.flush()
            if actor_user_id:
                await write_audit(
                    self.session,
                    hub_id=self.hub_id,
                    user_id=actor_user_id,
                    action="mcp.grant.revoke",
                    resource=str(grant_id),
                    details={"server_id": str(g.server_id), "discovery_invalidated": True},
                )
        return g

    async def _grants_for(self, server_id: uuid.UUID) -> list[McpGrant]:
        result = await self.session.execute(
            select(McpGrant).where(McpGrant.hub_id == self.hub_id, McpGrant.server_id == server_id)
        )
        return list(result.scalars().all())

    async def authorize_tool(
        self,
        *,
        server_id: uuid.UUID,
        tool: str,
        ctx: McpAuthzContext,
    ) -> AuthzDecision:
        """Execution-time source of truth (also used for catalog filtering)."""
        if ctx.hub_id != self.hub_id:
            return AuthzDecision(False, "mcp_hub_mismatch")
        server = await self.get_server(server_id)
        if not server:
            # Do not reveal cross-hub existence
            return AuthzDecision(False, REASON_SERVER_NOT_FOUND)
        if not server.enabled:
            return AuthzDecision(False, REASON_SERVER_DISABLED)
        grants = await self._grants_for(server_id)
        return evaluate_grants_for_tool(grants, ctx=ctx, tool=tool)

    async def tool_allowed(
        self,
        server_id: uuid.UUID,
        tool: str,
        *,
        role: str,
        user_id: uuid.UUID,
        project_id: uuid.UUID | None = None,
        hub_id: str | None = None,
    ) -> bool:
        """Compat wrapper — prefer authorize_tool with McpAuthzContext."""
        ctx = McpAuthzContext(
            hub_id=hub_id or self.hub_id,
            user_id=user_id,
            role=role,
            project_id=project_id,
        )
        decision = await self.authorize_tool(server_id=server_id, tool=tool, ctx=ctx)
        return decision.allowed

    async def discover(
        self,
        server_id: uuid.UUID,
        *,
        user_id: uuid.UUID | None = None,
        force: bool = False,
    ) -> dict[str, Any]:
        server = await self.get_server(server_id)
        if not server:
            raise LookupError("server_not_found")
        if not server.enabled:
            cfg = dict(server.config or {})
            health = apply_health(cfg, state=LifecycleState.DISABLED, message="server disabled")
            server.config = cfg
            server.status = LifecycleState.DISABLED.value
            await self.session.flush()
            return {"ok": False, "server_id": str(server_id), "health": health}

        cfg = dict(server.config or {})
        corr = new_correlation_id()
        fp = discovery_fingerprint(cfg, server.transport)
        epoch = grant_epoch(cfg)
        cached = read_cache(cfg)
        if not force and cached and cached.fresh(fingerprint=fp, grant_epoch=epoch):
            health = apply_health(
                cfg,
                state=LifecycleState.READY,
                correlation_id=corr,
                extra={
                    "protocol_version": cached.protocol_version,
                    "tool_count": len(cached.tools),
                    "cache_hit": True,
                },
            )
            cfg["_discovered_tools"] = cached.tools
            cfg["_discovered_resources"] = cached.resources
            cfg["_discovered_prompts"] = cached.prompts
            cfg.pop("_discovery_stale", None)
            server.config = cfg
            server.status = LifecycleState.READY.value
            await self.session.flush()
            return {
                "ok": True,
                "server_id": str(server_id),
                "health": health,
                "tools": cached.tools,
                "resources": cached.resources,
                "prompts": cached.prompts,
                "cache_hit": True,
                "correlation_id": corr,
            }

        cfg["_sandbox_audit"] = {
            "hub_id": self.hub_id,
            "tenant_id": self.hub_id,
            "actor_id": str(user_id) if user_id else None,
            "tool": "discover",
            "server_id": str(server_id),
            "trace_id": corr,
        }
        cfg["_pool_key"] = pool_key(hub_id=self.hub_id, server_id=str(server_id))
        apply_health(cfg, state=LifecycleState.CONNECTING, correlation_id=corr)
        server.config = cfg
        server.status = LifecycleState.CONNECTING.value
        await self.session.flush()

        t0 = time.perf_counter()
        remote = (server.transport or "").lower() in {"http", "streamable_http", "streamable-http", "sse"}
        breaker = circuit_for(f"{self.hub_id}:{server_id}") if remote else None

        async def _do_discover():
            if breaker:
                breaker.before_call()
            return await discover_async(cfg, server.transport)

        try:
            if remote:
                result = await with_bounded_retry(
                    _do_discover,
                    policy=RetryPolicy(max_attempts=3),
                    operation="discover",
                    allow_retry=True,
                )
            else:
                result = await _do_discover()
            if breaker:
                breaker.record_success()
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            state = LifecycleState.DEGRADED if result.degraded else LifecycleState.READY
            health = apply_health(
                cfg,
                state=state,
                correlation_id=corr,
                extra={
                    "protocol_version": result.protocol_version,
                    "server_info": result.server_info,
                    "capabilities": result.capabilities,
                    "tool_count": len(result.tools),
                    "latency_ms": elapsed_ms,
                    "warnings": result.warnings,
                    "cache_hit": False,
                },
            )
            cfg["_discovered_tools"] = result.tools
            cfg["_discovered_resources"] = result.resources
            cfg["_discovered_prompts"] = result.prompts
            cfg.pop("_discovery_stale", None)
            write_cache(
                cfg,
                DiscoveryCache(
                    fingerprint=fp,
                    fetched_at=time.time(),
                    ttl_seconds=cache_ttl_seconds(cfg),
                    protocol_version=result.protocol_version,
                    server_info=result.server_info,
                    tools=result.tools,
                    resources=result.resources,
                    prompts=result.prompts,
                    grant_epoch=epoch,
                ),
            )
            server.config = cfg
            server.status = state.value
            server.protocol_version = result.protocol_version
            await self.session.flush()
            if user_id:
                await write_audit(
                    self.session,
                    hub_id=self.hub_id,
                    user_id=user_id,
                    action="mcp.discover",
                    resource=str(server_id),
                    details={
                        "tool_count": len(result.tools),
                        "latency_ms": elapsed_ms,
                        "correlation_id": corr,
                        "degraded": result.degraded,
                        "warnings": result.warnings[:8],
                    },
                )
            return {
                "ok": True,
                "server_id": str(server_id),
                "health": health,
                "tools": result.tools,
                "resources": result.resources,
                "prompts": result.prompts,
                "warnings": result.warnings,
                "correlation_id": corr,
            }
        except McpRuntimeError as exc:
            if breaker:
                breaker.record_failure()
            state = state_from_error_code(exc.error.code)
            health = apply_health(
                cfg,
                state=state,
                correlation_id=exc.error.correlation_id or corr,
                error_code=exc.error.code,
                message=exc.error.message,
                extra={"category": exc.error.category.value},
            )
            # Keep previous tools if any, mark stale — never silent-clear without status
            if cfg.get("_discovered_tools"):
                cfg["_discovery_stale"] = True
            server.config = cfg
            server.status = state.value
            await self.session.flush()
            import logging

            logging.getLogger(__name__).warning(
                "mcp_discover_failed",
                extra=operator_log_fields(
                    correlation_id=exc.error.correlation_id or corr,
                    code=exc.error.code,
                    category=exc.error.category,
                    server_id=str(server_id),
                ),
            )
            return {
                "ok": False,
                "server_id": str(server_id),
                "health": health,
                "tools_stale": bool(cfg.get("_discovery_stale")),
                **exc.error.to_dict(),
            }

    def _risk_for_tool(self, server: McpServer, tool: str) -> RiskClass:
        discovered = (server.config or {}).get("_discovered_tools") or []
        for t in discovered:
            if isinstance(t, dict) and str(t.get("name") or "") == tool:
                return infer_mcp_risk(
                    tool,
                    t.get("annotations") if isinstance(t.get("annotations"), dict) else {},
                )
        return infer_mcp_risk(tool, None)

    async def invoke(
        self,
        *,
        server_id: uuid.UUID,
        tool: str,
        arguments: dict,
        ctx: McpAuthzContext,
        approved: bool = False,
    ) -> InvokeResult:
        """Authorize immediately before side effect; strip spoofed scope keys from args."""
        decision = await self.authorize_tool(server_id=server_id, tool=tool, ctx=ctx)
        if not decision.allowed:
            await write_audit(
                self.session,
                hub_id=self.hub_id,
                user_id=ctx.user_id,
                action="mcp.deny",
                resource=str(server_id),
                details={**decision.to_audit_details(), "tool": tool, "args": _redact_args(arguments)},
            )
            raise McpInvokeDenied(
                SAFE_DENY_MESSAGE,
                reason_code=decision.reason_code,
                decision_id=decision.decision_id,
            )

        server = await self.get_server(server_id)
        if not server or not server.enabled:
            raise McpInvokeDenied(
                SAFE_DENY_MESSAGE,
                reason_code=REASON_SERVER_DISABLED,
                decision_id=decision.decision_id,
            )

        risk = self._risk_for_tool(server, tool)
        needs_approval = risk in {
            RiskClass.EXECUTE,
            RiskClass.EXTERNAL_SEND,
            RiskClass.PRODUCTION_CHANGE,
        }
        # High-risk gate: enabled STDIO is process execution — always approve in production;
        # also honor per-server sandbox.requires_approval / config.requires_approval.
        t_pre = (server.transport or "stdio").lower()
        cfg_pre = dict(server.config or {})
        sb_pre = cfg_pre.get("sandbox") if isinstance(cfg_pre.get("sandbox"), dict) else {}
        stdio_live = t_pre == "stdio" and bool(cfg_pre.get("enabled_runtime"))
        if stdio_live and resolve_execution_profile(config=cfg_pre) == ExecutionProfile.PRODUCTION:
            needs_approval = True
        if cfg_pre.get("requires_approval") or sb_pre.get("requires_approval"):
            needs_approval = True
        if sb_pre.get("allow_network"):
            needs_approval = True
        if needs_approval and not approved:
            deny = AuthzDecision(
                False,
                REASON_APPROVAL_REQUIRED,
                decision_id=decision.decision_id,
                matching_grant_ids=decision.matching_grant_ids,
                requires_approval=True,
            )
            await write_audit(
                self.session,
                hub_id=self.hub_id,
                user_id=ctx.user_id,
                action="mcp.deny",
                resource=str(server_id),
                details={**deny.to_audit_details(), "tool": tool, "risk": risk.value},
            )
            raise McpInvokeDenied(
                SAFE_DENY_MESSAGE,
                reason_code=REASON_APPROVAL_REQUIRED,
                decision_id=decision.decision_id,
            )

        # Re-check grants immediately before side effect (revoke race)
        decision2 = await self.authorize_tool(server_id=server_id, tool=tool, ctx=ctx)
        if not decision2.allowed:
            await write_audit(
                self.session,
                hub_id=self.hub_id,
                user_id=ctx.user_id,
                action="mcp.deny",
                resource=str(server_id),
                details={
                    **decision2.to_audit_details(),
                    "tool": tool,
                    "phase": "pre_side_effect",
                },
            )
            raise McpInvokeDenied(
                SAFE_DENY_MESSAGE,
                reason_code=decision2.reason_code,
                decision_id=decision2.decision_id,
            )

        safe_args = strip_scope_spoof_keys(arguments if isinstance(arguments, dict) else {})
        cfg = dict(server.config or {})
        t = (server.transport or "stdio").lower()
        cfg["_sandbox_audit"] = {
            "hub_id": self.hub_id,
            "tenant_id": self.hub_id,
            "project_id": str(ctx.project_id) if ctx.project_id else None,
            "actor_id": str(ctx.user_id),
            "tool": tool,
            "trace_id": decision2.decision_id,
            "server_id": str(server_id),
        }
        cfg["_pool_key"] = pool_key(hub_id=self.hub_id, server_id=str(server_id))

        if t == "stdio" and not cfg.get("enabled_runtime"):
            output = {
                "tool": tool,
                "status": "unimplemented",
                "runtime": "disabled",
                "error": "mcp_runtime_not_enabled",
                "hint": "Set config.enabled_runtime=true and command/args, or use transport=memory",
                "decision_id": decision2.decision_id,
            }
            await write_audit(
                self.session,
                hub_id=self.hub_id,
                user_id=ctx.user_id,
                action="mcp.invoke.stub",
                resource=str(server_id),
                details={"tool": tool, "status": "unimplemented", **decision2.to_audit_details()},
            )
            return InvokeResult(ok=False, output=output, decision=decision2)

        # Resolve schema + idempotency from discovery cache
        input_schema = None
        idempotent = False
        for tdef in (cfg.get("_discovered_tools") or []):
            if isinstance(tdef, dict) and str(tdef.get("name") or "") == tool:
                input_schema = tdef.get("input_schema") if isinstance(tdef.get("input_schema"), dict) else None
                ann = tdef.get("annotations") if isinstance(tdef.get("annotations"), dict) else {}
                idempotent = bool(ann.get("idempotentHint")) or (
                    isinstance(cfg.get("idempotent_tools"), list) and tool in cfg["idempotent_tools"]
                )
                break

        remote = t in {"http", "streamable_http", "streamable-http", "sse"}
        breaker = circuit_for(f"{self.hub_id}:{server_id}") if remote else None
        t0 = time.perf_counter()
        try:
            if breaker:
                breaker.before_call()

            async def _invoke():
                return await call_tool_async(
                    cfg,
                    t,
                    tool,
                    safe_args,
                    input_schema=input_schema,
                    idempotent=idempotent,
                )

            # Retries only when tool is marked idempotent (never duplicate side effects).
            if remote and idempotent:
                output = await with_bounded_retry(
                    _invoke,
                    policy=RetryPolicy(max_attempts=2),
                    operation="invoke",
                    allow_retry=True,
                )
            else:
                output = await _invoke()
            if breaker:
                breaker.record_success()
            apply_health(
                cfg,
                state=LifecycleState.READY,
                correlation_id=decision2.decision_id,
                extra={"last_invoke_ok": True},
            )
            server.config = cfg
        except McpRuntimeError as exc:
            if breaker:
                breaker.record_failure()
            output = exc.error.to_dict()
            output["tool"] = tool
            output["runtime"] = "mcp_sdk"
            if isinstance(cfg.get("_sandbox_plan_meta"), dict):
                output["sandbox"] = dict(cfg["_sandbox_plan_meta"])
            apply_health(
                cfg,
                state=state_from_error_code(exc.error.code),
                correlation_id=exc.error.correlation_id,
                error_code=exc.error.code,
                message=exc.error.message,
                extra={"category": exc.error.category.value},
            )
            server.config = cfg
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        output["duration_ms"] = elapsed_ms
        output["decision_id"] = decision2.decision_id
        output["reason_code"] = REASON_ALLOWED
        sandbox_meta = output.get("sandbox") if isinstance(output.get("sandbox"), dict) else {}
        await self.session.flush()
        await write_audit(
            self.session,
            hub_id=self.hub_id,
            user_id=ctx.user_id,
            action="mcp.invoke" if output.get("status") == "ok" else "mcp.invoke.error",
            resource=str(server_id),
            details={
                "tool": tool,
                "status": output.get("status"),
                "duration_ms": elapsed_ms,
                "args": _redact_args(safe_args),
                "project_id": str(ctx.project_id) if ctx.project_id else None,
                "actor_id": str(ctx.user_id),
                "trace_id": decision2.decision_id,
                "correlation_id": output.get("correlation_id") or decision2.decision_id,
                "category": output.get("category"),
                "idempotent": idempotent,
                **sandbox_meta,
                **decision2.to_audit_details(),
            },
        )
        ok = bool(output.get("status") == "ok" or output.get("ok"))
        try:
            from ai_hub_core.observability.metrics import record_tool, set_mcp_health

            timed_out = str(output.get("category") or "").lower() in {"timeout", "deadline"}
            record_tool(
                tool_class="mcp",
                outcome="success" if ok else "fail",
                timeout=timed_out,
            )
            set_mcp_health(healthy=ok or str(output.get("status")) == "unimplemented")
        except Exception:  # noqa: BLE001
            pass
        return InvokeResult(
            ok=ok,
            output=output,
            decision=decision2,
        )

    async def invoke_namespaced(
        self,
        *,
        tool_id: str,
        arguments: dict,
        ctx: McpAuthzContext,
        approved: bool = False,
    ) -> InvokeResult:
        parsed = parse_mcp_tool_id(tool_id)
        if not parsed:
            raise McpInvokeDenied(SAFE_DENY_MESSAGE, reason_code="invalid_mcp_tool_id")
        server_slug, tool_name = parsed
        servers = await self.list_servers(include_disabled=False)
        server = next((s for s in servers if _slug_name(s.name) == server_slug), None)
        if not server:
            raise McpInvokeDenied(SAFE_DENY_MESSAGE, reason_code=REASON_SERVER_NOT_FOUND)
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
            ctx=ctx,
            approved=approved,
        )

    async def tool_specs_for_user(
        self,
        *,
        ctx: McpAuthzContext,
        query: str | None = None,
        limit: int = 32,
        max_schema_tokens: int = 12_000,
    ) -> list[ToolSpec]:
        """Discovery-time filter uses the same authorize_tool policy as execution.

        Enforces mcp.* namespace (no native collision), tool count limit, and schema
        token budget with transparent degradation metadata on truncated specs.
        """
        limit = max(1, min(int(limit), 64))
        q = (query or "").strip().lower()
        specs: list[ToolSpec] = []
        schema_tokens = 0
        degraded: list[dict[str, str]] = []
        servers = await self.list_servers(include_disabled=False)
        for server in servers:
            cfg = dict(server.config or {})
            # Stale after grant revoke — force refresh when auto_discover / memory
            tools = cfg.get("_discovered_tools")
            stale = bool(cfg.get("_discovery_stale"))
            if not tools or stale:
                if (server.transport or "").lower() in {"memory", "fixture", "inprocess"} or cfg.get(
                    "auto_discover"
                ):
                    disc = await self.discover(server.id, user_id=ctx.user_id, force=stale)
                    if not disc.get("ok") and not tools:
                        degraded.append(
                            {
                                "server": server.name,
                                "reason": str(disc.get("error") or "discover_failed"),
                                "correlation_id": str(disc.get("correlation_id") or ""),
                            }
                        )
                        continue
                    cfg = dict(server.config or {})
                    tools = cfg.get("_discovered_tools") or tools or []
                elif not tools:
                    continue
            for t in tools:
                if not isinstance(t, dict):
                    continue
                name = str(t.get("name") or "")
                if not name:
                    continue
                decision = await self.authorize_tool(server_id=server.id, tool=name, ctx=ctx)
                if not decision.allowed:
                    continue
                tid = mcp_tool_id(server.name, name)
                desc = str(t.get("description") or name)
                if q and q not in tid.lower() and q not in desc.lower() and q not in name.lower():
                    continue
                risk = infer_mcp_risk(
                    name, t.get("annotations") if isinstance(t.get("annotations"), dict) else {}
                )
                schema = (
                    t.get("input_schema")
                    if isinstance(t.get("input_schema"), dict)
                    else {"type": "object", "properties": {}}
                )
                tok = estimate_schema_tokens(schema)
                if schema_tokens + tok > max_schema_tokens and specs:
                    degraded.append(
                        {
                            "server": server.name,
                            "tool": name,
                            "reason": "schema_token_budget",
                        }
                    )
                    continue
                schema_tokens += tok
                ann = t.get("annotations") if isinstance(t.get("annotations"), dict) else {}
                specs.append(
                    ToolSpec(
                        id=tid,
                        display_name=f"{server.name}/{name}",
                        description=f"[MCP:{server.name}] {desc}"[:500],
                        kind=ToolKind.MCP,
                        input_schema=schema,
                        output_schema=t.get("output_schema")
                        if isinstance(t.get("output_schema"), dict)
                        else None,
                        provider="mcp",
                        server_id=str(server.id),
                        server_name=server.name,
                        transport=server.transport,
                        execution_location=(
                            "mcp_sandbox"
                            if (server.transport or "").lower() == "stdio"
                            else "mcp_remote"
                        ),
                        risk=risk,
                        requires_approval=(
                            risk
                            in {
                                RiskClass.EXECUTE,
                                RiskClass.EXTERNAL_SEND,
                                RiskClass.PRODUCTION_CHANGE,
                            }
                            or (server.transport or "").lower() == "stdio"
                            or bool(cfg.get("requires_approval"))
                            or bool((cfg.get("sandbox") or {}).get("requires_approval"))
                        ),
                        timeout_seconds=float(cfg.get("timeout") or 60),
                        idempotent=bool(ann.get("idempotentHint")),
                        meta={
                            "bare_name": name,
                            "authz_reason": decision.reason_code,
                            "lifecycle": (cfg.get("_health") or {}).get("status"),
                        },
                    )
                )
                if len(specs) >= limit:
                    degraded.append({"reason": "tool_limit", "limit": str(limit)})
                    break
            if len(specs) >= limit:
                break

        kept, collisions = filter_colliding_specs(specs)
        if collisions:
            degraded.extend(collisions)
        # Attach degradation for callers that inspect meta on first spec / chat
        if degraded and kept:
            meta = dict(kept[0].meta or {})
            meta["catalog_degraded"] = degraded[:32]
            kept[0].meta = meta
        elif degraded and not kept:
            # Return empty but chat path should surface correlation — stash on manager
            self._last_catalog_degraded = degraded  # type: ignore[attr-defined]
        return kept

    def last_catalog_degradation(self) -> list[dict[str, str]]:
        return list(getattr(self, "_last_catalog_degraded", []) or [])
