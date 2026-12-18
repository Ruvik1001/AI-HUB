"""MCP in chat tool loop — SDK memory fixture + mock LLM tool directive."""

from __future__ import annotations

import os
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

os.environ["LLM_MOCK"] = "1"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite://"
os.environ["JWT_SECRET"] = "test-secret-at-least-32-bytes-long!!"
os.environ["HUB_ID"] = "test"
os.environ["HUB_MODE"] = "shared"
os.environ["AIHUB_ALLOW_SHARED_MULTI_TENANT"] = "1"

import ai_hub_core.db as db_mod
from ai_hub_core.auth import hash_password
from ai_hub_core.db import Base
from ai_hub_core.models import Role, User


@pytest.fixture
async def client():
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_mod._engine = engine
    db_mod._session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    from ai_hub_api.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    await engine.dispose()
    db_mod._engine = None
    db_mod._session_factory = None


async def _owner_headers(client: AsyncClient) -> dict[str, str]:
    email = f"owner-{uuid.uuid4().hex[:8]}@ex.com"
    assert db_mod._session_factory
    async with db_mod._session_factory() as session:
        session.add(
            User(
                hub_id="test",
                email=email,
                password_hash=hash_password("password123"),
                display_name="Owner",
                role=Role.OWNER,
            )
        )
        await session.commit()
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": "password123"})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_mcp_register_discover_grant_chat_tool(client):
    h = await _owner_headers(client)
    reg = await client.post(
        "/api/v1/mcp/servers",
        headers=h,
        json={"name": "echo", "transport": "memory", "config": {"fixture": "echo"}},
    )
    assert reg.status_code == 200, reg.text
    sid = reg.json()["id"]

    disc = await client.post(f"/api/v1/mcp/servers/{sid}/discover", headers=h, json={})
    assert disc.status_code == 200, disc.text
    body = disc.json()
    assert body.get("ok") is True
    names = {t["name"] for t in body.get("tools") or []}
    assert "echo_msg" in names

    grant = await client.post(
        "/api/v1/mcp/grants",
        headers=h,
        json={"server_id": sid, "role": "owner", "tool_allow": ["*"]},
    )
    assert grant.status_code == 200, grant.text

    catalog = await client.get("/api/v1/mcp/catalog", headers=h)
    assert catalog.status_code == 200
    ids = [t["id"] for t in catalog.json().get("tools") or []]
    assert any(i.startswith("mcp.echo.") and "echo_msg" in i for i in ids)
    tool_id = next(i for i in ids if "echo_msg" in i)

    # Mock LLM executes [[tool:id|{json}]] via chat tool_executor
    chat = await client.post(
        "/api/v1/chat",
        headers=h,
        json={
            "message": f'Please run [[tool:{tool_id}|{{"text":"hub-mcp"}}]]',
            "session_mode": "agent",
            "channel": "web",
        },
    )
    assert chat.status_code == 200, chat.text
    data = chat.json()
    content = data.get("reply") or ""
    assert "hub-mcp" in content or "tool=" in content
    trace = data.get("tool_trace") or []
    assert any(t.get("tool") == tool_id for t in trace)


@pytest.mark.asyncio
async def test_mcp_denied_even_if_requested(client):
    h = await _owner_headers(client)
    reg = await client.post(
        "/api/v1/mcp/servers",
        headers=h,
        json={"name": "echo2", "transport": "memory", "config": {"fixture": "echo"}},
    )
    sid = reg.json()["id"]
    await client.post(f"/api/v1/mcp/servers/{sid}/discover", headers=h, json={})
    # Deny all via empty allow (no grant) — catalog empty
    catalog = await client.get("/api/v1/mcp/catalog", headers=h)
    ids = [t["id"] for t in catalog.json().get("tools") or [] if "echo2" in t["id"]]
    assert ids == []

    # Manual invoke without grant
    denied = await client.post(
        "/api/v1/mcp/invoke",
        headers=h,
        json={"server_id": sid, "tool": "echo_msg", "arguments": {"text": "x"}},
    )
    assert denied.status_code == 403


@pytest.mark.asyncio
async def test_mcp_deny_overrides_allow(client):
    h = await _owner_headers(client)
    reg = await client.post(
        "/api/v1/mcp/servers",
        headers=h,
        json={"name": "echo3", "transport": "memory", "config": {"fixture": "echo"}},
    )
    sid = reg.json()["id"]
    await client.post(f"/api/v1/mcp/servers/{sid}/discover", headers=h, json={})
    await client.post(
        "/api/v1/mcp/grants",
        headers=h,
        json={
            "server_id": sid,
            "role": "owner",
            "tool_allow": ["*"],
            "tool_deny": ["echo_msg"],
        },
    )
    denied = await client.post(
        "/api/v1/mcp/invoke",
        headers=h,
        json={"server_id": sid, "tool": "echo_msg", "arguments": {"text": "nope"}},
    )
    assert denied.status_code == 403


@pytest.mark.asyncio
async def test_mcp_ssrf_blocked(client):
    from ai_hub_mcp_manager.errors import McpRuntimeError
    from ai_hub_mcp_manager.network_policy import validate_mcp_http_url

    with pytest.raises(McpRuntimeError) as ei:
        validate_mcp_http_url("http://127.0.0.1:9/mcp")
    assert ei.value.error.code == "ssrf_blocked"


@pytest.mark.asyncio
async def test_mcp_schema_validation_via_sdk(client):
    """Invalid args fail at SDK/tool layer without fake success."""
    h = await _owner_headers(client)
    reg = await client.post(
        "/api/v1/mcp/servers",
        headers=h,
        json={"name": "echo4", "transport": "memory", "config": {"fixture": "echo"}},
    )
    sid = reg.json()["id"]
    await client.post(f"/api/v1/mcp/servers/{sid}/discover", headers=h, json={})
    await client.post(
        "/api/v1/mcp/grants",
        headers=h,
        json={"server_id": sid, "role": "owner", "tool_allow": ["*"]},
    )
    bad = await client.post(
        "/api/v1/mcp/invoke",
        headers=h,
        json={"server_id": sid, "tool": "add_numbers", "arguments": {"a": "x", "b": 1}},
    )
    assert bad.status_code == 200
    body = bad.json()
    assert body.get("status") != "ok" or body.get("ok") is False or body.get("is_error")
