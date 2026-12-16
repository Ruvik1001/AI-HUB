from __future__ import annotations

import os

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

os.environ["LLM_MOCK"] = "1"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite://"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["HUB_ID"] = "test"
os.environ["HUB_MODE"] = "shared"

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
