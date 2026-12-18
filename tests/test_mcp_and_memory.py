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


async def _register(client: AsyncClient, email: str | None = None) -> str:
    r = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email or f"u-{uuid.uuid4().hex[:8]}@ex.com",
            "password": "password123",
        },
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


async def _seed_owner() -> tuple[str, str]:
    """Insert owner directly so shared hubs can test Operator Mode."""
    email = f"owner-{uuid.uuid4().hex[:8]}@ex.com"
    assert db_mod._session_factory
    async with db_mod._session_factory() as session:
        user = User(
            hub_id="test",
            email=email,
            password_hash=hash_password("password123"),
            display_name="Owner",
            role=Role.OWNER,
        )
        session.add(user)
        await session.commit()

    return email, "password123"


@pytest.mark.asyncio
async def test_profile_survives(client):
    tok = await _register(client)
    h = {"Authorization": f"Bearer {tok}"}
    await client.put(
        "/api/v1/profile",
        headers=h,
        json={"notes": "prefer pytest", "code_preferences": "typed"},
    )
    p = await client.get("/api/v1/profile", headers=h)
    assert p.json()["notes"] == "prefer pytest"
    chat = await client.post("/api/v1/chat", headers=h, json={"message": "hi", "session_mode": "ask"})
    assert chat.status_code == 200


@pytest.mark.asyncio
async def test_mcp_deny_without_grant(client):
    email, password = await _seed_owner()
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    tok = login.json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    s = await client.post(
        "/api/v1/mcp/servers",
        headers=h,
        json={"name": "filesystem", "transport": "stdio", "config": {}},
    )
    assert s.status_code == 200, s.text
    sid = s.json()["id"]
    denied = await client.post(
        "/api/v1/mcp/invoke",
        headers=h,
        json={"server_id": sid, "tool": "read", "arguments": {}},
    )
    assert denied.status_code == 403
    await client.post(
        "/api/v1/mcp/grants",
        headers=h,
        json={"server_id": sid, "role": "owner", "tool_allow": ["read"]},
    )
    stub = await client.post(
        "/api/v1/mcp/invoke",
        headers=h,
        json={"server_id": sid, "tool": "read", "arguments": {"path": "x"}},
    )
    assert stub.status_code == 200
    body = stub.json()
    # Grant passes authz; runtime stays honest until enabled_runtime + command.
    assert body.get("status") == "unimplemented"
    assert body.get("runtime") in {"disabled", "stub", "mcp_sdk_present"}
    assert body.get("ok") is not True or body.get("status") != "ok"


@pytest.mark.asyncio
async def test_operator_owner_vs_member(client):
    email, password = await _seed_owner()
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    owner_tok = login.json()["access_token"]
    ok = await client.post(
        "/api/v1/operator/enable",
        headers={"Authorization": f"Bearer {owner_tok}"},
        json={"password": password},
    )
    assert ok.status_code == 200, ok.text

    member_tok = await _register(client)
    forbidden = await client.post(
        "/api/v1/operator/enable",
        headers={"Authorization": f"Bearer {member_tok}"},
        json={"password": "password123"},
    )
    assert forbidden.status_code == 403


@pytest.mark.asyncio
async def test_projects_remote_local(client):
    tok = await _register(client)
    h = {"Authorization": f"Bearer {tok}"}
    remote = await client.post(
        "/api/v1/projects",
        headers=h,
        json={"name": "r1", "mode": "remote", "git_url": "https://example.com/r.git"},
    )
    assert remote.status_code == 200
    pid = remote.json()["id"]
    idx = await client.post(f"/api/v1/projects/{pid}/index", headers=h)
    assert idx.status_code == 200
    body = idx.json()
    # example.com is not allowlisted — must fail closed, not fake indexed
    assert body.get("ok") is False
    assert body.get("status") in {"denied", "clone_failed", "unavailable", "error", "failed"}
    assert "host_not_allowlisted" in str(body.get("error") or "") or body.get("runtime") == "clone_analyze"
    local = await client.post(
        "/api/v1/projects",
        headers=h,
        json={"name": "l1", "mode": "local", "local_alias": "C:/work/proj"},
    )
    assert local.status_code == 200
    assert local.json()["meta"]["tree_uploaded"] is False


@pytest.mark.asyncio
async def test_task_resume(client):
    tok = await _register(client)
    h = {"Authorization": f"Bearer {tok}"}
    t = await client.post(
        "/api/v1/tasks",
        headers=h,
        json={"title": "long job", "needs_confirmation": True},
    )
    tid = t.json()["id"]
    await client.post(f"/api/v1/tasks/{tid}/confirm", headers=h)
    done = await client.post(f"/api/v1/tasks/{tid}/run", headers=h)
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "completed"


@pytest.mark.asyncio
async def test_usage_export_csv(client):
    tok = await _register(client)
    h = {"Authorization": f"Bearer {tok}"}
    await client.post("/api/v1/chat", headers=h, json={"message": "cost me", "session_mode": "ask"})
    csv_resp = await client.get("/api/v1/usage/export?fmt=csv&days=7", headers=h)
    assert csv_resp.status_code == 200
    assert "cost_usd" in csv_resp.text
