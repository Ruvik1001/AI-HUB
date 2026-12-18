"""Cross-hub isolation: hub A must not read hub B resources."""

from __future__ import annotations

import os

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

os.environ["LLM_MOCK"] = "1"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite://"
os.environ["JWT_SECRET"] = "test-secret-at-least-32-bytes-long!!"
os.environ["HUB_MODE"] = "shared"
os.environ["AIHUB_ALLOW_SHARED_MULTI_TENANT"] = "1"
os.environ["AIHUB_APPROVALS_MEMORY"] = "1"

import ai_hub_core.db as db_mod
from ai_hub_core.auth import create_token, hash_password
from ai_hub_core.config import Settings
from ai_hub_core.db import Base
from ai_hub_core.models import Conversation, Role, User
from ai_hub_memory.service import MemoryService
from ai_hub_projects.service import ProjectService
from ai_hub_tasks.service import TaskService


@pytest.fixture
async def engine():
    eng = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_mod._engine = eng
    db_mod._session_factory = async_sessionmaker(eng, expire_on_commit=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()
    db_mod._engine = None
    db_mod._session_factory = None


async def _user(session, *, hub_id: str, email: str) -> User:
    u = User(
        hub_id=hub_id,
        email=email,
        password_hash=hash_password("password123"),
        display_name=email.split("@")[0],
        role=Role.OWNER,
    )
    session.add(u)
    await session.flush()
    return u


@pytest.mark.asyncio
async def test_services_cannot_cross_hub(engine):
    assert db_mod._session_factory
    async with db_mod._session_factory() as session:
        a = await _user(session, hub_id="hub-a", email="a@ex.com")
        b = await _user(session, hub_id="hub-b", email="b@ex.com")
        session.add(Conversation(hub_id="hub-a", user_id=a.id, title="secret-a"))
        mem_a = MemoryService(session, "hub-a", a.id)
        await mem_a.upsert(scope="user", key="k", content="secret-from-a")
        proj_a = ProjectService(session, "hub-a", a.id)
        p = await proj_a.create_local(name="pa", local_alias="/tmp/a")
        task_a = TaskService(session, "hub-a", a.id)
        t = await task_a.create("ta")
        await session.commit()

        mem_b = MemoryService(session, "hub-b", b.id)
        assert await mem_b.search("secret-from") == []

        # Direct get by id from wrong hub filtered
        assert await ProjectService(session, "hub-b", b.id).get(p.id) is None
        assert await TaskService(session, "hub-b", b.id).get(t.id) is None
        listed = await ProjectService(session, "hub-b", b.id).list()
        assert all(x.id != p.id for x in listed)


@pytest.mark.asyncio
async def test_jwt_hub_mismatch_rejected(engine):
    assert db_mod._session_factory
    async with db_mod._session_factory() as session:
        a = await _user(session, hub_id="hub-a", email="jwt-a@ex.com")
        await session.commit()
        settings = Settings(hub_id="hub-b", jwt_secret="test-secret-at-least-32-bytes-long!!")
        tok = create_token(settings, subject=str(a.id), hub_id="hub-a", role=Role.OWNER)
        prev = os.environ.get("HUB_ID")
        os.environ["HUB_ID"] = "hub-b"
        try:
            # Settings are cached — clear so HUB_ID=hub-b is seen
            from ai_hub_core.config import get_settings

            get_settings.cache_clear() if hasattr(get_settings, "cache_clear") else None
            from ai_hub_api.main import app

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                r = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {tok}"})
                assert r.status_code == 401
        finally:
            if prev is None:
                os.environ.pop("HUB_ID", None)
            else:
                os.environ["HUB_ID"] = prev
