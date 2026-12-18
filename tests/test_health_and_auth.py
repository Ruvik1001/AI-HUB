from __future__ import annotations

import os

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
from ai_hub_core.db import Base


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


@pytest.mark.asyncio
async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_owner_link_code_and_tokens(client):
    import uuid

    from ai_hub_core.auth import hash_password
    from ai_hub_core.models import Role, User

    email = f"owner-prov-{uuid.uuid4().hex[:6]}@ex.com"
    password = "password123"
    assert db_mod._session_factory
    async with db_mod._session_factory() as session:
        session.add(
            User(
                hub_id="test",
                email=email,
                password_hash=hash_password(password),
                display_name="Owner",
                role=Role.OWNER,
            )
        )
        await session.commit()

    login = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    tok = login.json()["access_token"]

    invited = await client.post(
        "/api/v1/users/invite",
        headers={"Authorization": f"Bearer {tok}"},
        json={"email": "prov-member@example.com", "with_link": True, "with_tokens": True},
    )
    assert invited.status_code == 200, invited.text
    body = invited.json()
    assert body["password"]
    assert body["link_code"]
    assert body["access_token"]
    assert body["refresh_token"]

    link = await client.post(
        "/api/v1/users/link-code",
        headers={"Authorization": f"Bearer {tok}"},
        json={"email": "prov-member@example.com"},
    )
    assert link.status_code == 200, link.text
    assert link.json()["link_code"]

    issued = await client.post(
        "/api/v1/users/tokens",
        headers={"Authorization": f"Bearer {tok}"},
        json={"email": "prov-member@example.com"},
    )
    assert issued.status_code == 200, issued.text
    me = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {issued.json()['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "prov-member@example.com"


@pytest.mark.asyncio
async def test_refresh_rotates_tokens(client):
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "refresh@example.com", "password": "password123", "display_name": "R"},
    )
    assert reg.status_code == 200, reg.text
    refresh = reg.json()["refresh_token"]
    access = reg.json()["access_token"]

    bad = await client.post("/api/v1/auth/refresh", json={"refresh_token": access})
    assert bad.status_code == 401

    ok = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["access_token"] != access

    me = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "refresh@example.com"


@pytest.mark.asyncio
async def test_register_login_isolation(client):
    r1 = await client.post(
        "/api/v1/auth/register",
        json={"email": "a@example.com", "password": "password123", "display_name": "A"},
    )
    assert r1.status_code == 200, r1.text
    tok_a = r1.json()["access_token"]

    r2 = await client.post(
        "/api/v1/auth/register",
        json={"email": "b@example.com", "password": "password123", "display_name": "B"},
    )
    assert r2.status_code == 200
    tok_b = r2.json()["access_token"]

    ca = await client.post(
        "/api/v1/chat",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"message": "hello from A about fastapi", "session_mode": "ask"},
    )
    assert ca.status_code == 200, ca.text
    conv_id = ca.json()["conversation_id"]

    lb = await client.get(
        "/api/v1/conversations",
        headers={"Authorization": f"Bearer {tok_b}"},
    )
    assert lb.status_code == 200
    assert all(c["id"] != conv_id for c in lb.json())
