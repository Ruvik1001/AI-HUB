"""Durable jobs evidence — Redis broker unavailable + PG lease reclaim (unit).

These tests document the P1 contract without requiring live Redis/Postgres:
enqueue reports failure honestly; expired leases return to claimable state.
Live Compose/Redis evidence remains the CI `compose` / redis jobs when available.
"""

from __future__ import annotations

import os
import time
import uuid

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

os.environ.setdefault("AIHUB_SKIP_ARQ", "1")
os.environ.setdefault("AIHUB_ALLOW_INLINE_TASKS", "1")

import ai_hub_core.db as db_mod
from ai_hub_core.auth import hash_password
from ai_hub_core.db import Base
from ai_hub_core.models import Role, User
from ai_hub_tasks.outbox import enqueue_outbox, list_unpublished
from ai_hub_tasks.reconciliation import recover_expired_leases
from ai_hub_tasks.service import TaskService, TaskStatus, enqueue_task_job


@pytest.fixture
async def session_user():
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
            hub_id="evidence",
            email=f"e-{uuid.uuid4().hex[:6]}@ex.com",
            password_hash=hash_password("password123"),
            display_name="e",
            role=Role.OWNER,
        )
        session.add(u)
        await session.flush()
        yield session, u
    await eng.dispose()
    db_mod._engine = None
    db_mod._session_factory = None


@pytest.mark.asyncio
async def test_enqueue_reports_broker_skip_honestly(monkeypatch):
    monkeypatch.setenv("AIHUB_SKIP_ARQ", "1")
    out = await enqueue_task_job(task_id=str(uuid.uuid4()), hub_id="evidence", user_id=str(uuid.uuid4()))
    assert out["ok"] is False
    assert out["error"] == "arq_skipped"


@pytest.mark.asyncio
async def test_outbox_survives_broker_unavailable(session_user):
    session, user = session_user
    svc = TaskService(session, "evidence", user.id)
    task = await svc.create("durable", handler="echo", payload={"message": "x"})
    await enqueue_outbox(
        session,
        hub_id="evidence",
        aggregate_id=str(task.id),
        event_type="task.enqueue",
        payload={"task_id": str(task.id), "hub_id": "evidence", "user_id": str(user.id)},
    )
    unpublished = await list_unpublished(session, limit=10)
    assert any(str(u.aggregate_id) == str(task.id) for u in unpublished)
    # Broker skip does not delete outbox rows
    enq = await enqueue_task_job(task_id=str(task.id), hub_id="evidence", user_id=str(user.id))
    assert enq["ok"] is False
    still = await list_unpublished(session, limit=10)
    assert any(str(u.aggregate_id) == str(task.id) for u in still)


@pytest.mark.asyncio
async def test_expired_lease_reclaimed_to_retry_or_queued(session_user):
    session, user = session_user
    svc = TaskService(session, "evidence", user.id)
    task = await svc.create("lease", handler="echo", payload={"message": "y"})
    claimed = await svc.claim(
        session,
        task_id=task.id,
        hub_id="evidence",
        user_id=user.id,
        worker_id="w1",
        respect_tenant_limits=False,
    )
    assert claimed and claimed.status == TaskStatus.RUNNING.value
    # Expire lease in checkpoint + column
    cp = dict(claimed.checkpoint or {})
    cp["lease_until"] = time.time() - 10
    cp["lease_owner"] = "w1"
    claimed.checkpoint = cp
    claimed.lease_until = time.time() - 10
    await session.flush()

    recovered = await recover_expired_leases(session)
    assert any(t.id == claimed.id for t in recovered)
    await session.refresh(claimed)
    assert claimed.status == TaskStatus.RETRY.value
    assert claimed.lease_owner is None
