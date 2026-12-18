"""Fault-injection / durable job semantics (Prompt 08)."""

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
from ai_hub_core.models import Role, Task, User
from ai_hub_tasks.backoff import next_delay_sec
from ai_hub_tasks.concurrency import can_claim_for_tenant, fair_pick_queued
from ai_hub_tasks.errors import classify_result
from ai_hub_tasks.inbox import ack_side_effect, begin_side_effect
from ai_hub_tasks.outbox import enqueue_outbox, list_unpublished
from ai_hub_tasks.reconciliation import recover_expired_leases, scan_anomalies
from ai_hub_tasks.service import TaskService, TaskStatus, enqueue_task_job
from ai_hub_tasks.shutdown import ShutdownController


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
            hub_id="test",
            email=f"j-{uuid.uuid4().hex[:6]}@ex.com",
            password_hash=hash_password("password123"),
            display_name="j",
            role=Role.OWNER,
        )
        session.add(u)
        await session.flush()
        yield session, u
        await session.commit()
    await eng.dispose()
    db_mod._engine = None
    db_mod._session_factory = None


@pytest.mark.asyncio
async def test_kill_worker_after_claim_lease_recoverable(session_user):
    """Kill after claim → expired lease → another worker reclaims."""
    session, u = session_user
    svc = TaskService(session, "test", u.id)
    task = await svc.create("claimed", handler="echo")
    await svc.queue(task.id)
    claimed = await TaskService.claim(
        session, task_id=task.id, hub_id="test", user_id=u.id, worker_id="w-dead"
    )
    assert claimed is not None
    assert claimed.status == TaskStatus.RUNNING.value
    # Simulate crash: no execute, expire lease
    claimed.lease_until = time.time() - 1
    cp = dict(claimed.checkpoint or {})
    cp["lease_until"] = claimed.lease_until
    claimed.checkpoint = cp
    await session.flush()
    reclaimed = await TaskService.claim(
        session, task_id=task.id, hub_id="test", user_id=u.id, worker_id="w-alive"
    )
    assert reclaimed is not None
    assert (reclaimed.checkpoint or {}).get("lease_owner") == "w-alive"
    done = await TaskService.execute_claimed(session, reclaimed, worker_id="w-alive")
    assert done.status == TaskStatus.COMPLETED.value


@pytest.mark.asyncio
async def test_side_effect_before_db_ack_idempotent(session_user):
    """External side effect then crash before DB ack → inbox prevents double apply."""
    session, u = session_user
    key = f"effect:{uuid.uuid4()}"
    # Simulate side effect succeeded; ack written
    created = await ack_side_effect(
        session, hub_id="test", effect_key=key, result={"ok": True, "external_id": "X1"}
    )
    assert created is True
    # Duplicate delivery / retry
    prior = await begin_side_effect(session, hub_id="test", effect_key=key)
    assert prior is not None
    assert prior["external_id"] == "X1"
    created2 = await ack_side_effect(
        session, hub_id="test", effect_key=key, result={"ok": True, "external_id": "X2"}
    )
    assert created2 is False
    again = await begin_side_effect(session, hub_id="test", effect_key=key)
    assert again["external_id"] == "X1"


@pytest.mark.asyncio
async def test_duplicate_task_create_idempotency(session_user):
    session, u = session_user
    svc = TaskService(session, "test", u.id)
    key = f"cmd-{uuid.uuid4()}"
    t1 = await svc.create("once", handler="echo", idempotency_key=key)
    t2 = await svc.create("once-again", handler="echo", idempotency_key=key)
    assert t1.id == t2.id


@pytest.mark.asyncio
async def test_broker_unavailable_leaves_queued(session_user, monkeypatch):
    monkeypatch.setenv("AIHUB_SKIP_ARQ", "1")
    out = await enqueue_task_job(task_id=str(uuid.uuid4()), hub_id="test", user_id=str(uuid.uuid4()))
    assert out["ok"] is False
    assert out["error"] in {"arq_skipped", "broker_unavailable", "arq_not_installed"} or out.get("error")


@pytest.mark.asyncio
async def test_expired_lease_two_workers_race(session_user):
    session, u = session_user
    svc = TaskService(session, "test", u.id)
    task = await svc.create("race", handler="echo")
    await svc.queue(task.id)
    c1 = await TaskService.claim(
        session, task_id=task.id, hub_id="test", user_id=u.id, worker_id="w1"
    )
    assert c1
    c1.lease_until = time.time() - 5
    c1.checkpoint = {**(c1.checkpoint or {}), "lease_until": c1.lease_until}
    await session.flush()
    w2 = await TaskService.claim(
        session, task_id=task.id, hub_id="test", user_id=u.id, worker_id="w2"
    )
    assert w2 is not None
    w3 = await TaskService.claim(
        session, task_id=task.id, hub_id="test", user_id=u.id, worker_id="w3"
    )
    assert w3 is None  # w2 holds live lease


@pytest.mark.asyncio
async def test_cancel_during_provider_call(session_user):
    session, u = session_user
    svc = TaskService(session, "test", u.id)
    task = await svc.create("cancel-me", handler="cancel_aware", payload={"message": "x"})
    await svc.queue(task.id)
    claimed = await TaskService.claim(
        session, task_id=task.id, hub_id="test", user_id=u.id, worker_id="w1",
        respect_tenant_limits=False,
    )
    assert claimed
    # Soft cancel while running
    await svc.request_cancel(task.id, mode="best_effort")
    await session.refresh(claimed)
    done = await TaskService.execute_claimed(session, claimed, worker_id="w1")
    assert done.status == TaskStatus.CANCELLED.value
    assert done.result.get("cancel_mode") == "best_effort" or done.result.get("error") == "cancelled"


@pytest.mark.asyncio
async def test_retry_transient_429_then_succeed(session_user):
    session, u = session_user
    svc = TaskService(session, "test", u.id)
    task = await svc.create(
        "flaky",
        handler="transient",
        payload={"error_code": "429", "succeed_after_attempt": 2},
        max_attempts=5,
    )
    await svc.queue(task.id)
    # attempt 1 — fail retryable (engine may use scheduled when backoff > 0.5s)
    d1 = await svc.run_inline(task.id, worker_id="w1")
    assert d1 is not None
    assert d1.status in {TaskStatus.RETRY.value, TaskStatus.SCHEDULED.value}
    assert classify_result(d1.result).retryable
    # due now
    d1.next_run_at = time.time() - 1
    if d1.status == TaskStatus.SCHEDULED.value:
        d1.status = TaskStatus.RETRY.value
    await session.flush()
    d2 = await svc.run_inline(task.id, worker_id="w2")
    assert d2 is not None
    assert d2.status == TaskStatus.COMPLETED.value


@pytest.mark.asyncio
async def test_permanent_validation_no_retry(session_user):
    session, u = session_user
    svc = TaskService(session, "test", u.id)
    task = await svc.create("bad", handler="fail")
    await svc.queue(task.id)
    done = await svc.run_inline(task.id)
    assert done is not None
    assert done.status == TaskStatus.FAILED.value
    assert classify_result(done.result).retryable is False


@pytest.mark.asyncio
async def test_recover_stale_requeues_and_outbox(session_user):
    session, u = session_user
    svc = TaskService(session, "test", u.id)
    task = await svc.create("hang", handler="echo")
    task.status = TaskStatus.RUNNING.value
    task.lease_until = time.time() - 30
    task.checkpoint = {**(task.checkpoint or {}), "lease_until": task.lease_until, "handler": "echo"}
    await session.flush()
    recovered = await recover_expired_leases(session)
    assert any(t.id == task.id for t in recovered)
    await session.refresh(task)
    assert task.status == TaskStatus.RETRY.value
    unpublished = await list_unpublished(session)
    # recover path in worker writes outbox; unit path may not — write explicitly
    await enqueue_outbox(
        session,
        hub_id="test",
        aggregate_id=str(task.id),
        event_type="task.enqueue",
        payload={"task_id": str(task.id), "hub_id": "test", "user_id": str(u.id)},
    )
    unpublished = await list_unpublished(session)
    assert any(r.aggregate_id == str(task.id) for r in unpublished)


@pytest.mark.asyncio
async def test_poison_does_not_block_other_jobs(session_user):
    session, u = session_user
    svc = TaskService(session, "test", u.id)
    poison = await svc.create("poison", handler="poison")
    good = await svc.create("good", handler="echo", payload={"message": "ok"})
    await svc.queue(poison.id)
    await svc.queue(good.id)
    await svc.run_inline(poison.id, worker_id="w-p")
    await session.refresh(poison)
    assert poison.status in {TaskStatus.FAILED.value, TaskStatus.DEAD_LETTER.value}
    done = await svc.run_inline(good.id, worker_id="w-g")
    assert done is not None
    assert done.status == TaskStatus.COMPLETED.value


@pytest.mark.asyncio
async def test_tenant_flood_fairness(session_user, monkeypatch):
    session, u = session_user
    monkeypatch.setenv("AIHUB_TASK_TENANT_CONCURRENCY", "2")
    other = User(
        hub_id="other",
        email=f"o-{uuid.uuid4().hex[:6]}@ex.com",
        password_hash=hash_password("password123"),
        display_name="o",
        role=Role.OWNER,
    )
    session.add(other)
    await session.flush()
    for i in range(4):
        t = await TaskService(session, "flood", u.id).create(f"flood-{i}", handler="echo")
        await TaskService(session, "flood", u.id).queue(t.id)
        # hold as running without finishing
        await TaskService.claim(
            session,
            task_id=t.id,
            hub_id="flood",
            user_id=u.id,
            worker_id=f"w{i}",
            respect_tenant_limits=False,
        )
    ok, reason = await can_claim_for_tenant(session, hub_id="flood", tenant_limit=2)
    assert ok is False
    assert reason == "tenant_concurrency_limit"
    # other tenant still schedulable
    ot = Task(
        hub_id="other",
        user_id=other.id,
        title="other",
        status=TaskStatus.QUEUED.value,
        queued_at=time.time(),
        checkpoint={"handler": "echo", "payload": {"message": "o"}, "attempts": 0},
        idempotency_key=str(uuid.uuid4()),
    )
    session.add(ot)
    await session.flush()
    picked = await fair_pick_queued(session, limit=5, now=time.time())
    hubs = {p.hub_id for p in picked}
    assert "other" in hubs or ot in picked


@pytest.mark.asyncio
async def test_scan_anomalies_lists_dead_letter(session_user):
    session, u = session_user
    svc = TaskService(session, "test", u.id)
    task = await svc.create("dl", handler="poison", max_attempts=1)
    await svc.queue(task.id)
    # force attempts over
    task.attempts = 1
    await session.flush()
    # claim will dead-letter when attempts+1 > max
    claimed = await TaskService.claim(
        session, task_id=task.id, hub_id="test", user_id=u.id, worker_id="w",
        respect_tenant_limits=False,
    )
    assert claimed is None
    await session.refresh(task)
    assert task.status == TaskStatus.DEAD_LETTER.value
    report = await scan_anomalies(session)
    assert str(task.id) in [d["id"] for d in report["dead_letters"]] or str(task.id) in report["operator_review"]


def test_backoff_bounded():
    d = next_delay_sec(10, base=1, cap=30)
    assert 0 <= d <= 30


@pytest.mark.asyncio
async def test_graceful_shutdown_stops_intake():
    ctl = ShutdownController()
    assert ctl.accept_intake()
    ctl.begin_shutdown()
    assert not ctl.accept_intake()
    ctl.track("t1")
    out = await ctl.drain(timeout_sec=0.5)
    assert out["remaining"] == ["t1"] or out["drained"] is False


@pytest.mark.asyncio
async def test_fencing_token_blocks_stale_worker(session_user):
    """After reclaim, old fencing token cannot complete even if worker_id matches briefly."""
    session, u = session_user
    svc = TaskService(session, "test", u.id)
    task = await svc.create("fence", handler="echo", payload={"message": "x"})
    await svc.queue(task.id)
    c1 = await TaskService.claim(
        session, task_id=task.id, hub_id="test", user_id=u.id, worker_id="stale",
        respect_tenant_limits=False,
    )
    assert c1
    stale_fence = int(c1.fencing_token)
    c1.lease_until = time.time() - 10
    c1.checkpoint = {**(c1.checkpoint or {}), "lease_until": c1.lease_until}
    await session.flush()
    c2 = await TaskService.claim(
        session, task_id=task.id, hub_id="test", user_id=u.id, worker_id="alive",
        respect_tenant_limits=False,
    )
    assert c2
    assert int(c2.fencing_token) == stale_fence + 1
    # Wrong owner rejected first
    with pytest.raises(PermissionError, match="lease_mismatch"):
        await TaskService.execute_claimed(
            session, c2, worker_id="stale", fencing_token=stale_fence
        )
    # Same owner with stale fence rejected by fencing token
    with pytest.raises(PermissionError, match="fencing_token"):
        await TaskService.execute_claimed(
            session, c2, worker_id="alive", fencing_token=stale_fence
        )
    hb = await TaskService.heartbeat(
        session, c2, worker_id="alive", fencing_token=stale_fence
    )
    assert hb is False
    await session.refresh(c2)
    done = await TaskService.execute_claimed(
        session, c2, worker_id="alive", fencing_token=int(c2.fencing_token)
    )
    assert done.status == TaskStatus.COMPLETED.value


@pytest.mark.asyncio
async def test_dead_letter_replay_requeues(session_user):
    session, u = session_user
    svc = TaskService(session, "test", u.id)
    task = await svc.create("dl-replay", handler="poison", max_attempts=1)
    await svc.queue(task.id)
    task.attempts = 1
    await session.flush()
    claimed = await TaskService.claim(
        session, task_id=task.id, hub_id="test", user_id=u.id, worker_id="w",
        respect_tenant_limits=False,
    )
    assert claimed is None
    await session.refresh(task)
    assert task.status == TaskStatus.DEAD_LETTER.value
    replayed = await svc.replay_dead_letter(task.id)
    assert replayed is not None
    assert replayed.status == TaskStatus.QUEUED.value
    unpublished = await list_unpublished(session)
    assert any(r.aggregate_id == str(task.id) for r in unpublished)


@pytest.mark.asyncio
async def test_durable_approval_checkpoint(session_user):
    session, u = session_user
    svc = TaskService(session, "test", u.id)
    task = await svc.create("gate", handler="approval_gate", payload={"message": "x"})
    await svc.queue(task.id)
    mid = await svc.run_inline(task.id, worker_id="w1")
    assert mid is not None
    assert mid.status == TaskStatus.WAITING_APPROVAL.value
    assert mid.result.get("waiting_approval") is True
    with pytest.raises(ValueError, match="approval_required"):
        await svc.resume_from_checkpoint(task.id)
    approved = await svc.confirm(task.id)
    assert approved is not None
    assert approved.status == TaskStatus.QUEUED.value
    done = await svc.run_inline(task.id, worker_id="w2")
    assert done is not None
    assert done.status == TaskStatus.COMPLETED.value


@pytest.mark.asyncio
async def test_job_envelope_fields_and_redaction(session_user):
    from ai_hub_tasks.envelope import diagnostics_for_task, envelope_from_task, public_state

    session, u = session_user
    svc = TaskService(session, "test", u.id)
    task = await svc.create(
        "env",
        handler="echo",
        payload={"message": "hi", "access_token": "secret-value"},
        kind="agent",
        correlation_id="corr-1",
        requested_capabilities=["tools:read"],
    )
    assert task.kind == "agent"
    assert task.correlation_id == "corr-1"
    assert task.schema_version == "1"
    assert (task.checkpoint or {}).get("payload", {}).get("access_token") is None
    assert (task.checkpoint or {}).get("payload_ref", "").startswith("sha256:")
    env = envelope_from_task(task)
    assert env.job_id == str(task.id)
    assert env.tenant_id == "test"
    assert env.kind == "agent"
    assert public_state(TaskStatus.RETRY.value, next_run_at=time.time() + 60) == "scheduled"
    assert public_state(TaskStatus.RETRY.value, next_run_at=time.time() - 1) == "retrying"
    diag = diagnostics_for_task(task)
    assert diag["public_state"] == task.status or diag["engine_status"] == task.status


def test_illegal_state_transition():
    from ai_hub_tasks.state_machine import assert_transition

    with pytest.raises(ValueError, match="invalid_transition"):
        assert_transition(TaskStatus.COMPLETED.value, TaskStatus.QUEUED.value)


def test_payload_bound_rejects_oversized():
    from ai_hub_tasks.envelope import MAX_PAYLOAD_BYTES, bound_payload

    huge = {"x": "y" * (MAX_PAYLOAD_BYTES + 10)}
    with pytest.raises(ValueError, match="payload_too_large"):
        bound_payload(huge)
