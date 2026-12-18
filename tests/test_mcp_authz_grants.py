"""MCP authorization / grants — tenant, project, revoke, expiry, spoof resistance."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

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
os.environ["AIHUB_APPROVALS_MEMORY"] = "1"

import ai_hub_core.db as db_mod
from ai_hub_core.auth import hash_password
from ai_hub_core.db import Base
from ai_hub_core.models import Project, Role, User
from ai_hub_mcp_manager.authz import (
    REASON_ALLOWED,
    REASON_GRANT_EXPIRED,
    REASON_GRANT_REVOKED,
    REASON_PROJECT_MISMATCH,
    REASON_PROJECT_REQUIRED,
    SAFE_DENY_MESSAGE,
    McpAuthzContext,
    evaluate_grants_for_tool,
    strip_scope_spoof_keys,
)
from ai_hub_mcp_manager.manager import McpManager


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


async def _user_headers(
    client: AsyncClient,
    *,
    role: Role = Role.OWNER,
    hub_id: str = "test",
    email: str | None = None,
) -> tuple[dict[str, str], User]:
    email = email or f"u-{uuid.uuid4().hex[:8]}@ex.com"
    assert db_mod._session_factory
    async with db_mod._session_factory() as session:
        u = User(
            hub_id=hub_id,
            email=email,
            password_hash=hash_password("password123"),
            display_name="U",
            role=role,
        )
        session.add(u)
        await session.commit()
        await session.refresh(u)
        user = u
    # Login only works for HUB_ID=test settings — for cross-hub use manager directly
    if hub_id != "test":
        return {}, user
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": "password123"})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user


def test_strip_scope_spoof_keys():
    cleaned = strip_scope_spoof_keys(
        {"text": "hi", "project_id": str(uuid.uuid4()), "hub_id": "evil", "user_id": "x"}
    )
    assert cleaned == {"text": "hi"}


def test_evaluate_project_scoped_fail_closed():
    class G:
        id = uuid.uuid4()
        role = "owner"
        user_id = None
        project_id = uuid.uuid4()
        tool_allow = ["*"]
        tool_deny = []
        expires_at = None
        revoked_at = None

    g = G()
    ctx_missing = McpAuthzContext(
        hub_id="h", user_id=uuid.uuid4(), role="owner", project_id=None
    )
    d1 = evaluate_grants_for_tool([g], ctx=ctx_missing, tool="echo_msg")
    assert not d1.allowed
    assert d1.reason_code == REASON_PROJECT_REQUIRED

    ctx_other = McpAuthzContext(
        hub_id="h", user_id=uuid.uuid4(), role="owner", project_id=uuid.uuid4()
    )
    d2 = evaluate_grants_for_tool([g], ctx=ctx_other, tool="echo_msg")
    assert not d2.allowed
    assert d2.reason_code == REASON_PROJECT_MISMATCH

    ctx_ok = McpAuthzContext(
        hub_id="h", user_id=uuid.uuid4(), role="owner", project_id=g.project_id
    )
    d3 = evaluate_grants_for_tool([g], ctx=ctx_ok, tool="echo_msg")
    assert d3.allowed
    assert d3.reason_code == REASON_ALLOWED


def test_evaluate_expired_and_revoked():
    class G:
        id = uuid.uuid4()
        role = "owner"
        user_id = None
        project_id = None
        tool_allow = ["*"]
        tool_deny = []
        expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        revoked_at = None

    ctx = McpAuthzContext(hub_id="h", user_id=uuid.uuid4(), role="owner")
    d = evaluate_grants_for_tool([G()], ctx=ctx, tool="t")
    assert not d.allowed and d.reason_code == REASON_GRANT_EXPIRED

    class R(G):
        expires_at = None
        revoked_at = datetime.now(timezone.utc)

    d2 = evaluate_grants_for_tool([R()], ctx=ctx, tool="t")
    assert not d2.allowed and d2.reason_code == REASON_GRANT_REVOKED


def test_user_grant_not_inherited():
    uid_a = uuid.uuid4()
    uid_b = uuid.uuid4()

    class G:
        id = uuid.uuid4()
        role = None
        user_id = uid_a
        project_id = None
        tool_allow = ["*"]
        tool_deny = []
        expires_at = None
        revoked_at = None

    d = evaluate_grants_for_tool(
        [G()],
        ctx=McpAuthzContext(hub_id="h", user_id=uid_b, role="owner"),
        tool="echo_msg",
    )
    assert not d.allowed


def test_role_change_drops_effective_rights():
    class G:
        id = uuid.uuid4()
        role = "member"
        user_id = None
        project_id = None
        tool_allow = ["*"]
        tool_deny = []
        expires_at = None
        revoked_at = None

    uid = uuid.uuid4()
    as_member = evaluate_grants_for_tool(
        [G()], ctx=McpAuthzContext(hub_id="h", user_id=uid, role="member"), tool="t"
    )
    as_owner = evaluate_grants_for_tool(
        [G()], ctx=McpAuthzContext(hub_id="h", user_id=uid, role="owner"), tool="t"
    )
    assert as_member.allowed
    assert not as_owner.allowed  # role subject is exact match, not inheritance


def test_service_identity_role():
    class G:
        id = uuid.uuid4()
        role = "service"
        user_id = None
        project_id = None
        tool_allow = ["*"]
        tool_deny = []
        expires_at = None
        revoked_at = None

    d = evaluate_grants_for_tool(
        [G()],
        ctx=McpAuthzContext(
            hub_id="h", user_id=uuid.uuid4(), role="service", identity_kind="service"
        ),
        tool="t",
    )
    assert d.allowed


@pytest.mark.asyncio
async def test_grant_requires_subject(client):
    h, _ = await _user_headers(client)
    reg = await client.post(
        "/api/v1/mcp/servers",
        headers=h,
        json={"name": "echo-subj", "transport": "memory", "config": {"fixture": "echo"}},
    )
    sid = reg.json()["id"]
    bad = await client.post(
        "/api/v1/mcp/grants",
        headers=h,
        json={"server_id": sid, "tool_allow": ["*"]},
    )
    assert bad.status_code == 400


@pytest.mark.asyncio
async def test_project_grant_isolation_and_revoke(client):
    h, user = await _user_headers(client)
    assert db_mod._session_factory
    async with db_mod._session_factory() as session:
        pa = Project(
            hub_id="test",
            owner_user_id=user.id,
            name="pa",
            mode="local",
            local_alias="/a",
        )
        pb = Project(
            hub_id="test",
            owner_user_id=user.id,
            name="pb",
            mode="local",
            local_alias="/b",
        )
        session.add_all([pa, pb])
        await session.commit()
        await session.refresh(pa)
        await session.refresh(pb)
        pid_a, pid_b = pa.id, pb.id

    reg = await client.post(
        "/api/v1/mcp/servers",
        headers=h,
        json={"name": "echo-proj", "transport": "memory", "config": {"fixture": "echo"}},
    )
    sid = reg.json()["id"]
    await client.post(f"/api/v1/mcp/servers/{sid}/discover", headers=h, json={})
    grant = await client.post(
        "/api/v1/mcp/grants",
        headers=h,
        json={
            "server_id": sid,
            "role": "owner",
            "project_id": str(pid_a),
            "tool_allow": ["*"],
        },
    )
    assert grant.status_code == 200, grant.text
    gid = grant.json()["id"]

    # Project B context → deny
    denied = await client.post(
        "/api/v1/mcp/invoke",
        headers=h,
        json={
            "server_id": sid,
            "tool": "echo_msg",
            "arguments": {"text": "x", "project_id": str(pid_a)},  # spoof ignored for authz
            "project_id": str(pid_b),
            "approved": True,
        },
    )
    assert denied.status_code == 403
    body = denied.json()
    detail = body.get("detail") or body
    if isinstance(detail, dict):
        assert detail.get("error") == SAFE_DENY_MESSAGE
        assert detail.get("reason_code") == REASON_PROJECT_MISMATCH

    # Project A → allow
    ok = await client.post(
        "/api/v1/mcp/invoke",
        headers=h,
        json={
            "server_id": sid,
            "tool": "echo_msg",
            "arguments": {"text": "ok"},
            "project_id": str(pid_a),
            "approved": True,
        },
    )
    assert ok.status_code == 200, ok.text
    assert ok.json().get("status") == "ok" or ok.json().get("ok") is True

    # Revoke → next invoke denied
    rev = await client.delete(f"/api/v1/mcp/grants/{gid}", headers=h)
    assert rev.status_code == 200
    after = await client.post(
        "/api/v1/mcp/invoke",
        headers=h,
        json={
            "server_id": sid,
            "tool": "echo_msg",
            "arguments": {"text": "x"},
            "project_id": str(pid_a),
            "approved": True,
        },
    )
    assert after.status_code == 403
    det = after.json().get("detail") or after.json()
    if isinstance(det, dict):
        assert det.get("reason_code") == REASON_GRANT_REVOKED


@pytest.mark.asyncio
async def test_expired_grant_blocks_invoke(client):
    h, _ = await _user_headers(client)
    reg = await client.post(
        "/api/v1/mcp/servers",
        headers=h,
        json={"name": "echo-exp", "transport": "memory", "config": {"fixture": "echo"}},
    )
    sid = uuid.UUID(reg.json()["id"])
    await client.post(f"/api/v1/mcp/servers/{sid}/discover", headers=h, json={})
    past = datetime.now(timezone.utc) - timedelta(minutes=5)
    grant = await client.post(
        "/api/v1/mcp/grants",
        headers=h,
        json={
            "server_id": str(sid),
            "role": "owner",
            "tool_allow": ["*"],
            "expires_at": past.isoformat(),
        },
    )
    assert grant.status_code == 200, grant.text
    denied = await client.post(
        "/api/v1/mcp/invoke",
        headers=h,
        json={"server_id": str(sid), "tool": "echo_msg", "arguments": {"text": "x"}, "approved": True},
    )
    assert denied.status_code == 403
    det = denied.json().get("detail") or denied.json()
    if isinstance(det, dict):
        assert det.get("reason_code") == REASON_GRANT_EXPIRED


@pytest.mark.asyncio
async def test_cross_hub_server_invisible(client):
    """Tenant B manager cannot see/invoke Tenant A server (safe deny)."""
    assert db_mod._session_factory
    async with db_mod._session_factory() as session:
        mgr_a = McpManager(session, "hub-a")
        server = await mgr_a.register_server(
            "echo-a", "memory", {"fixture": "echo", "enabled_runtime": True}
        )
        await mgr_a.discover(server.id)
        await mgr_a.set_grant(server.id, role="owner", tool_allow=["*"])
        await session.commit()
        sid = server.id

        mgr_b = McpManager(session, "hub-b")
        assert await mgr_b.get_server(sid) is None
        ctx_b = McpAuthzContext(hub_id="hub-b", user_id=uuid.uuid4(), role="owner")
        decision = await mgr_b.authorize_tool(server_id=sid, tool="echo_msg", ctx=ctx_b)
        assert not decision.allowed


@pytest.mark.asyncio
async def test_catalog_hides_after_revoke(client):
    h, _ = await _user_headers(client)
    reg = await client.post(
        "/api/v1/mcp/servers",
        headers=h,
        json={"name": "echo-cat", "transport": "memory", "config": {"fixture": "echo"}},
    )
    sid = reg.json()["id"]
    await client.post(f"/api/v1/mcp/servers/{sid}/discover", headers=h, json={})
    g = await client.post(
        "/api/v1/mcp/grants",
        headers=h,
        json={"server_id": sid, "role": "owner", "tool_allow": ["*"]},
    )
    gid = g.json()["id"]
    cat1 = await client.get("/api/v1/mcp/catalog", headers=h)
    assert any("echo-cat" in t["id"] for t in cat1.json().get("tools") or [])
    await client.delete(f"/api/v1/mcp/grants/{gid}", headers=h)
    cat2 = await client.get("/api/v1/mcp/catalog", headers=h)
    assert not any("echo-cat" in t["id"] for t in cat2.json().get("tools") or [])


@pytest.mark.asyncio
async def test_list_grants_endpoint(client):
    h, _ = await _user_headers(client)
    reg = await client.post(
        "/api/v1/mcp/servers",
        headers=h,
        json={"name": "echo-list", "transport": "memory", "config": {"fixture": "echo"}},
    )
    sid = reg.json()["id"]
    await client.post(
        "/api/v1/mcp/grants",
        headers=h,
        json={"server_id": sid, "role": "admin", "tool_allow": ["echo_msg"]},
    )
    listed = await client.get("/api/v1/mcp/grants", headers=h)
    assert listed.status_code == 200
    assert len(listed.json().get("grants") or []) >= 1
