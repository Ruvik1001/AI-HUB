"""Scenario C: resume advances durable task (inline worker when Redis down)."""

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
os.environ["AIHUB_APPROVALS_MEMORY"] = "1"

import ai_hub_core.db as db_mod
from ai_hub_core.auth import hash_password
from ai_hub_core.db import Base
from ai_hub_core.models import Role, User


@pytest.fixture
async def client():
    os.environ["HUB_ID"] = "test"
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
async def test_resume_completes_inline(client):
    email = f"owner-{uuid.uuid4().hex[:6]}@ex.com"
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
    tok = login.json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    created = await client.post("/api/v1/tasks", headers=h, json={"title": "durable", "needs_confirmation": False})
    assert created.status_code == 200
    tid = created.json()["id"]

    # First resume — worker runs inline when enqueue fails
    r1 = await client.post(f"/api/v1/tasks/{tid}/run", headers=h)
    assert r1.status_code == 200, r1.text
    body = r1.json()
    assert body["status"] == "completed"
    assert body.get("result", {}).get("echo") == "durable"

    listed = await client.get("/api/v1/tasks", headers=h)
    assert listed.status_code == 200
    row = next(x for x in listed.json() if x["id"] == tid)
    assert row["status"] == "completed"
