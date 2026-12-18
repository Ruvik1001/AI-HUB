"""Honest MCP capability surface for product/UI — never claim GA without E2E evidence."""

from __future__ import annotations

from typing import Any

from ai_hub_mcp_manager.sdk_runtime import MCP_SDK_VERSION
from ai_hub_mcp_manager.sandbox.profiles import ExecutionProfile, resolve_execution_profile


def mcp_capability_report(*, sandbox_e2e_verified: bool = False) -> dict[str, Any]:
    """Return transport/auth/runtime facts for capabilities API and docs sync."""
    profile = resolve_execution_profile()
    return {
        "status": "beta",  # GA only after CI/staging E2E vs sandbox + reference servers
        "ga_claim": False,
        "sdk": {
            "package": "mcp",
            "pinned": MCP_SDK_VERSION,
            "range": ">=2.3.0,<2.4",
        },
        "transports": {
            "stdio": {
                "supported": True,
                "production": "container_sandbox_required",
                "session_reuse": True,
            },
            "streamable_http": {
                "supported": True,
                "aliases": ["http", "streamable-http"],
                "session_reuse": True,
            },
            "sse": {
                "supported": True,
                "legacy_compat_only": True,
                "session_reuse": False,
                "prefer": "streamable_http",
            },
            "memory": {
                "supported": True,
                "purpose": "tests_and_fixtures",
            },
        },
        "authorization": {
            "model": "default_deny_grants",
            "scopes": ["hub", "project", "role", "user", "tool_allow", "tool_deny", "expiry", "revoke"],
            "recheck_before_side_effect": True,
            "stale_tool_list_not_authorization": True,
            "resources_prompts_invoke": False,  # discover may list; no product invoke API
        },
        "remote_http_security": {
            "ssrf_policy": True,
            "dns_pin": True,
            "redirect_reauthorize": True,
            "strip_auth_cross_origin": True,
            "tls_no_downgrade": True,
            "per_server_egress_allowlist": True,
        },
        "stdio_sandbox": {
            "execution_profile": profile.value,
            "fail_closed_without_runtime": profile == ExecutionProfile.PRODUCTION,
            "trusted_local_dev_only": profile != ExecutionProfile.PRODUCTION,
            "live_container_e2e": "PASS" if sandbox_e2e_verified else "NOT_RUN",
        },
        "reliability": {
            "session_pool": True,
            "circuit_breaker": True,
            "bounded_retries_idempotent_only": True,
            "cancellation": True,
            "output_truncation": True,
            "secret_redaction": True,
            "correlation_ids": True,
        },
    }


def mcp_capability_detail() -> str:
    report = mcp_capability_report()
    return (
        f"SDK {report['sdk']['pinned']}; "
        "STDIO+Streamable HTTP+session pool; "
        "SSE legacy-only; grant recheck; SSRF pin-IP; "
        "sandbox fail-closed in production — not MCP GA"
    )
