"""Production /readyz must fail closed without Redis/worker (G-P1-05). /livez stays up."""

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
async def client(monkeypatch):
    monkeypatch.setenv("AIHUB_EXECUTION_PROFILE", "production")
    monkeypatch.delenv("AIHUB_READYZ_SOFT_REDIS", raising=False)
    monkeypatch.delenv("AIHUB_READYZ_SOFT_WORKER", raising=False)
    # Force Redis client miss
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")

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
    from ai_hub_core.redis_store import reset_redis_client

    reset_redis_client()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    await engine.dispose()
    db_mod._engine = None
    db_mod._session_factory = None
    reset_redis_client()


@pytest.mark.asyncio
async def test_livez_ok_when_redis_down(client):
    r = await client.get("/livez")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_readyz_503_when_redis_down_in_production(client):
    r = await client.get("/readyz")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["redis_required"] is True
    assert body["checks"]["db"] == "ok"


@pytest.mark.asyncio
async def test_readyz_soft_redis_escape(client, monkeypatch):
    monkeypatch.setenv("AIHUB_READYZ_SOFT_REDIS", "1")
    monkeypatch.setenv("AIHUB_READYZ_SOFT_WORKER", "1")
    r = await client.get("/readyz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["checks"]["redis_required"] is False


@pytest.mark.asyncio
async def test_readyz_dev_profile_db_only(monkeypatch):
    monkeypatch.setenv("AIHUB_EXECUTION_PROFILE", "dev")
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")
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
    from ai_hub_core.redis_store import reset_redis_client

    reset_redis_client()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        r = await ac.get("/readyz")
        assert r.status_code == 200
        assert r.json()["checks"]["redis_required"] is False
    await engine.dispose()
    db_mod._engine = None
    db_mod._session_factory = None
    reset_redis_client()
