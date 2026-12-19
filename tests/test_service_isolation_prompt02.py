"""Prompt 02 — process isolation, worker package fail-closed, MCP remote facade."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from ai_hub_mcp_manager.execution import (
    MODE_REMOTE,
    RemoteGatewayError,
    invoke_namespaced,
    mcp_execution_mode,
)
from ai_hub_worker.health_http import start_health_http, stop_health_http, update_health_state
from ai_hub_worker.package_requirements import (
    assert_role_packages,
    missing_modules,
    register_role_handlers,
    required_modules_for_role,
)
from ai_hub_worker.roles import ROLE_ALL, ROLE_CODING, ROLE_SCHEDULER

ROOT = Path(__file__).resolve().parents[1]


def test_mcp_gateway_app_exists():
    assert (ROOT / "apps/mcp-gateway/src/ai_hub_mcp_gateway/main.py").is_file()
    assert (ROOT / "apps/mcp-gateway/pyproject.toml").is_file()


def test_dockerfile_has_mcp_gateway_target():
    text = (ROOT / "deploy/docker/Dockerfile.runtime").read_text(encoding="utf-8")
    assert "AS mcp-gateway" in text
    assert "ai-hub-mcp-gateway" in text


def test_compose_declares_mcp_gateway():
    text = (ROOT / "deploy/docker/docker-compose.yml").read_text(encoding="utf-8")
    assert "mcp-gateway:" in text
    assert "AIHUB_MCP_EXECUTION" in text
    prod = (ROOT / "deploy/docker/docker-compose.prod.yml").read_text(encoding="utf-8")
    assert "mcp-gateway:" in prod
    assert "AIHUB_MCP_EXECUTION" in prod


def test_role_all_requires_integrations():
    assert "ai_hub_integrations" in required_modules_for_role(ROLE_ALL)
    assert "ai_hub_integrations" in required_modules_for_role(ROLE_CODING)
    assert required_modules_for_role(ROLE_SCHEDULER) == ()


def test_assert_role_packages_passes_for_workspace():
    assert_role_packages(role=ROLE_ALL)
    meta = register_role_handlers(role=ROLE_ALL)
    assert meta["integrations_handlers"] is True


def test_missing_modules_detects_absent_package():
    assert missing_modules(["definitely_not_a_real_aihub_module_xyz"]) == [
        "definitely_not_a_real_aihub_module_xyz"
    ]


def test_worker_health_http_livez(monkeypatch):
    stop_health_http()
    port = start_health_http(port=0)  # disabled when 0
    assert port is None
    # Bind ephemeral
    import socket

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    free_port = sock.getsockname()[1]
    sock.close()
    monkeypatch.setenv("AIHUB_WORKER_HEALTH_PORT", str(free_port))
    bound = start_health_http(role="all")
    assert bound == free_port
    update_health_state(ready=True, deployment_version="test")
    import urllib.request

    with urllib.request.urlopen(f"http://127.0.0.1:{free_port}/livez", timeout=2) as resp:
        body = resp.read().decode()
    assert '"status": "ok"' in body or '"status":"ok"' in body
    stop_health_http()


@pytest.mark.asyncio
async def test_remote_mcp_unreachable_does_not_raise(monkeypatch):
    monkeypatch.setenv("AIHUB_MCP_EXECUTION", MODE_REMOTE)
    monkeypatch.setenv("AIHUB_MCP_GATEWAY_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("AIHUB_MCP_GATEWAY_TIMEOUT_SEC", "1")
    assert mcp_execution_mode() == MODE_REMOTE
    session = AsyncMock()
    import uuid

    from ai_hub_mcp_manager.authz import McpAuthzContext

    ctx = McpAuthzContext(
        hub_id="hub",
        user_id=uuid.uuid4(),
        role="member",
        project_id=None,
    )
    result = await invoke_namespaced(
        session,
        "hub",
        tool_id="mcp.demo.echo",
        arguments={},
        ctx=ctx,
        approved=True,
    )
    assert result.ok is False
    assert result.output.get("isolated") is True
    assert result.output.get("error") in {
        "mcp_gateway_unreachable",
        "mcp_gateway_timeout",
        "mcp_gateway_error",
        "mcp_gateway_bad_json",
        "mcp_gateway_rejected",
    }


@pytest.mark.asyncio
async def test_remote_mcp_timeout_maps_to_isolated(monkeypatch):
    monkeypatch.setenv("AIHUB_MCP_EXECUTION", MODE_REMOTE)

    async def boom(*_a, **_k):
        raise RemoteGatewayError("mcp_gateway_timeout", "timed out", status=504)

    with patch("ai_hub_mcp_manager.execution._remote_post", boom):
        import uuid

        from ai_hub_mcp_manager.authz import McpAuthzContext

        ctx = McpAuthzContext(
            hub_id="hub",
            user_id=uuid.uuid4(),
            role="member",
            project_id=None,
        )
        result = await invoke_namespaced(
            AsyncMock(),
            "hub",
            tool_id="mcp.demo.echo",
            arguments={},
            ctx=ctx,
        )
        assert result.ok is False
        assert result.output["error"] == "mcp_gateway_timeout"


def test_apps_do_not_import_sibling_apps():
    """Architecture gate: one deployable app must not import another app's internals."""
    apps = ROOT / "apps"
    forbidden_roots = {
        "ai_hub_api",
        "ai_hub_worker",
        "ai_hub_bot",
        "ai_hub_mcp_gateway",
        "ai_hub_local_runtime",
        "ai_hub_local_bridge",
    }
    violations: list[str] = []
    for app_dir in apps.iterdir():
        if not app_dir.is_dir():
            continue
        src = app_dir / "src"
        if not src.is_dir():
            continue
        own = None
        for p in src.iterdir():
            if p.is_dir() and p.name.startswith("ai_hub_"):
                own = p.name
                break
        if not own:
            continue
        for py in src.rglob("*.py"):
            text = py.read_text(encoding="utf-8", errors="ignore")
            for other in forbidden_roots:
                if other == own:
                    continue
                if f"import {other}" in text or f"from {other}" in text:
                    violations.append(f"{py.relative_to(ROOT)} -> {other}")
    assert violations == [], f"cross-app imports: {violations}"


def test_link_codes_module_exists():
    assert (ROOT / "apps/api/src/ai_hub_api/link_codes.py").is_file()
