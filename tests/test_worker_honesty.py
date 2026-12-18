"""Worker and task resume must not fake success."""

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
from ai_hub_worker.main import run_task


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
async def test_run_task_missing_user_id_fails_closed():
    out = await run_task({}, str(uuid.uuid4()), "hub")
    assert out["status"] == "failed"
    assert out["error"] == "user_id_required"


@pytest.mark.asyncio
async def test_run_task_missing_is_failed():
    out = await run_task({}, str(uuid.uuid4()), "hub", str(uuid.uuid4()))
    assert out["status"] == "failed"
    err = str(out.get("error") or "")
    assert (
        err in {"task_not_found_or_not_claimable", "invalid_ids"}
        or err.startswith("db_error:")
        or err.startswith("worker_error:")
        or out.get("error") is None  # claim miss may return status failed with error set
    )


@pytest.mark.asyncio
async def test_task_resume_completes(client):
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
    tok = login.json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    created = await client.post(
        "/api/v1/tasks",
        headers=h,
        json={"title": "demo", "needs_confirmation": False},
    )
    assert created.status_code == 200, created.text
    tid = created.json()["id"]
    resumed = await client.post(f"/api/v1/tasks/{tid}/resume", headers=h)
    # With AIHUB_ALLOW_INLINE_TASKS=1 (conftest) resume executes via same registry
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["status"] == "completed"
    assert resumed.json().get("result", {}).get("ok") is True


@pytest.mark.asyncio
async def test_health_exposes_honesty_flags(client):
    r = await client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in {"ok", "degraded"}
    assert body.get("worker_task_execution") == "arq_run_task"
    assert body.get("mcp_invoke") in {"stub", "stdio_when_enabled", "sdk_v2_chat_when_granted"}
    assert "checks" in body
