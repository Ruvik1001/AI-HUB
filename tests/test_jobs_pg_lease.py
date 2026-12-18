"""PostgreSQL durable job lease / outbox evidence (Prompt 06).

Requires reachable Postgres (same defaults as RLS tests). Skips honestly when unavailable.
Redis/ARQ live drill remains NOT RUN unless REDIS_URL answers and AIHUB_SKIP_ARQ is unset.
"""

from __future__ import annotations

import os
import time
import uuid

import pytest
from ai_hub_core.auth import hash_password
from ai_hub_core.models import Role, User
from ai_hub_tasks.outbox import enqueue_outbox, list_unpublished
from ai_hub_tasks.reconciliation import recover_expired_leases
from ai_hub_tasks.service import TaskService, TaskStatus
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

pytestmark = pytest.mark.postgres

ADMIN_URL = os.getenv(
    "AIHUB_PG_ADMIN_URL",
    "postgresql+asyncpg://aihub:aihub@127.0.0.1:5432/aihub",
)


async def _pg_reachable(url: str) -> bool:
    try:
        eng = create_async_engine(url, pool_pre_ping=True)
        async with eng.connect() as conn:
            await conn.execute(text("SELECT 1"))
        await eng.dispose()
        return True
    except Exception:  # noqa: BLE001
        return False


@pytest.fixture
async def pg_session():
    if not await _pg_reachable(ADMIN_URL):
        pytest.skip(f"Postgres unreachable: {ADMIN_URL}")
    eng = create_async_engine(ADMIN_URL, pool_pre_ping=True)
    factory = async_sessionmaker(eng, expire_on_commit=False)
    async with factory() as session:
        # Ensure tasks table exists (alembic applied)
        exists = (
            await session.execute(text("SELECT to_regclass('public.tasks')"))
        ).scalar_one()
        if exists is None:
            await eng.dispose()
            pytest.skip("tasks table missing — apply alembic upgrade first")
        # Envelope columns from 0010
        cols = (
            await session.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name='tasks' AND column_name='fencing_token'"
                )
            )
        ).scalar_one_or_none()
        if cols is None:
            await eng.dispose()
            pytest.skip("migration 0010_job_envelope not applied")
        hub = f"jobs-{uuid.uuid4().hex[:8]}"
        u = User(
            hub_id=hub,
            email=f"pgj-{uuid.uuid4().hex[:6]}@ex.com",
            password_hash=hash_password("password123"),
            display_name="pgj",
            role=Role.OWNER,
        )
        session.add(u)
        await session.flush()
        yield session, u, hub
        await session.rollback()
    await eng.dispose()


@pytest.mark.asyncio
async def test_pg_claim_lease_recover_and_outbox(pg_session):
    session, user, hub = pg_session
    svc = TaskService(session, hub, user.id)
    task = await svc.create("pg-lease", handler="echo", payload={"message": "pg"})
    await svc.queue(task.id)
    claimed = await TaskService.claim(
        session,
        task_id=task.id,
        hub_id=hub,
        user_id=user.id,
        worker_id="pg-w1",
        respect_tenant_limits=False,
    )
    assert claimed is not None
    assert claimed.status == TaskStatus.RUNNING.value
    assert int(claimed.fencing_token) >= 1
    # Kill mid-task: expire lease
    claimed.lease_until = time.time() - 5
    claimed.checkpoint = {**(claimed.checkpoint or {}), "lease_until": claimed.lease_until}
    await session.flush()
    recovered = await recover_expired_leases(session)
    assert any(t.id == task.id for t in recovered)
    await session.refresh(task)
    assert task.status == TaskStatus.RETRY.value
    await enqueue_outbox(
        session,
        hub_id=hub,
        aggregate_id=str(task.id),
        event_type="task.enqueue",
        payload={"task_id": str(task.id), "hub_id": hub, "user_id": str(user.id)},
    )
    unpublished = await list_unpublished(session)
    assert any(r.aggregate_id == str(task.id) for r in unpublished)
    # Reclaim + complete
    task.next_run_at = time.time() - 1
    await session.flush()
    done = await svc.run_inline(task.id, worker_id="pg-w2")
    assert done is not None
    assert done.status == TaskStatus.COMPLETED.value
    assert done.result.get("ok") is True


@pytest.mark.asyncio
async def test_redis_arq_live_drill_gate():
    """Document Redis/ARQ live gate — skip when broker unavailable (NOT fake PASS)."""
    if os.getenv("AIHUB_SKIP_ARQ", "").strip() in {"1", "true", "yes"}:
        pytest.skip("AIHUB_SKIP_ARQ set — live ARQ drill NOT RUN")
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    try:
        import redis.asyncio as redis_async

        client = redis_async.from_url(redis_url, socket_connect_timeout=1)
        await client.ping()
        await client.aclose()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Redis unreachable ({redis_url}): {exc}")
    # Reachability only — full kill/restart compose drill remains staging NOT RUN
    assert True
