"""Product honesty endpoints for pilot UX."""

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
os.environ["AIHUB_ALLOW_INLINE_TASKS"] = "1"
os.environ["AIHUB_SKIP_ARQ"] = "1"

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
async def test_capabilities_and_dashboard(client):
    email = f"p-{uuid.uuid4().hex[:8]}@ex.com"
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123"},
    )
    assert reg.status_code == 200, reg.text
    h = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    caps = await client.get("/api/v1/product/capabilities", headers=h)
    assert caps.status_code == 200, caps.text
    body = caps.json()
    assert body["features"]["mcp"]["status"] == "beta"
    assert body["features"]["usage"]["status"] == "ready"
    assert body["features"]["artifacts"]["status"] == "beta"
    assert body["features"]["integrations"]["status"] == "beta"
    assert body["features"]["ops"]["status"] == "beta"
    assert "chat" in body["features"]
    # Never claim MCP GA via capabilities
    assert body["features"]["mcp"]["status"] != "ready"

    dash = await client.get("/api/v1/product/dashboard", headers=h)
    assert dash.status_code == 200, dash.text
    d = dash.json()
    assert "usage" in d
    assert "active_tasks" in d
    assert "projects" in d


@pytest.mark.asyncio
async def test_task_get_and_cancel(client):
    email = f"t-{uuid.uuid4().hex[:8]}@ex.com"
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123"},
    )
    h = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    created = await client.post("/api/v1/tasks", headers=h, json={"title": "cancel-me"})
    assert created.status_code == 200, created.text
    tid = created.json()["id"]
    got = await client.get(f"/api/v1/tasks/{tid}", headers=h)
    assert got.status_code == 200
    assert got.json()["title"] == "cancel-me"
    cancelled = await client.post(f"/api/v1/tasks/{tid}/cancel", headers=h)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
