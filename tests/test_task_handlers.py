"""Task handlers must not COMPLETE without real work; unknown → FAILED."""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

os.environ.setdefault("AIHUB_SKIP_ARQ", "1")
os.environ.setdefault("AIHUB_APPROVALS_MEMORY", "1")

import ai_hub_core.db as db_mod
from ai_hub_core.auth import hash_password
from ai_hub_core.db import Base
from ai_hub_core.models import Role, User
from ai_hub_tasks.handlers import run_handler
from ai_hub_tasks.service import TaskService


@pytest.mark.asyncio
async def test_echo_handler_works():
    out = await run_handler("echo", {"message": "hello"})
    assert out["ok"] is True
    assert out["echo"] == "hello"


@pytest.mark.asyncio
async def test_unknown_handler_fails():
    out = await run_handler("noop_complete", {})
    assert out["ok"] is False
    assert out["error"] == "unknown_or_missing_handler"


@pytest.mark.asyncio
async def test_create_rejects_unknown_handler():
    eng = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_mod._engine = eng
    db_mod._session_factory = async_sessionmaker(eng, expire_on_commit=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with db_mod._session_factory() as session:
        u = User(
            hub_id="test",
            email=f"t-{uuid.uuid4().hex[:6]}@ex.com",
            password_hash=hash_password("password123"),
            display_name="t",
            role=Role.OWNER,
        )
        session.add(u)
        await session.flush()
        svc = TaskService(session, "test", u.id)
        with pytest.raises(ValueError, match="unknown_handler"):
            await svc.create("x", handler="does_not_exist")
        # Corrupt checkpoint path: create echo then force bad handler → FAILED
        task = await svc.create("x", handler="echo")
        await svc.queue(task.id)
        await session.flush()
        cp = dict(task.checkpoint or {})
        cp["handler"] = "noop_complete"
        task.checkpoint = cp
        await session.flush()
        done = await svc.run_inline(task.id)
        assert done is not None
        assert done.status == "failed"
        assert done.result.get("ok") is False
        await session.commit()
    await eng.dispose()
    db_mod._engine = None
    db_mod._session_factory = None


@pytest.mark.asyncio
async def test_inline_echo_completes():
    eng = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_mod._engine = eng
    db_mod._session_factory = async_sessionmaker(eng, expire_on_commit=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with db_mod._session_factory() as session:
        u = User(
            hub_id="test",
            email=f"t-{uuid.uuid4().hex[:6]}@ex.com",
            password_hash=hash_password("password123"),
            display_name="t",
            role=Role.OWNER,
        )
        session.add(u)
        await session.flush()
        svc = TaskService(session, "test", u.id)
        task = await svc.create("hello-world", handler="echo")
        done = await svc.run_inline(task.id)
        assert done is not None
        assert done.status == "completed"
        assert done.result.get("echo") == "hello-world"
        await session.commit()
    await eng.dispose()
    db_mod._engine = None
    db_mod._session_factory = None
