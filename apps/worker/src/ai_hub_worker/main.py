from __future__ import annotations

import asyncio
import os
import time
import uuid
from typing import Any

from ai_hub_core.models import Task
from ai_hub_tasks.concurrency import fair_pick_queued
from ai_hub_tasks.metrics import collect_job_metrics
from ai_hub_tasks.outbox import dispatch_outbox_to_arq
from ai_hub_tasks.reconciliation import recover_expired_leases, scan_anomalies
from ai_hub_tasks.service import TaskService, TaskStatus, enqueue_task_job
from ai_hub_tasks.shutdown import SHUTDOWN
from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ai_hub_worker.roles import handler_allowed, resolve_role

_HEARTBEAT_TASK: asyncio.Task[None] | None = None


def _write_worker_heartbeat() -> None:
    from ai_hub_core.observability.context import deployment_version
    from ai_hub_core.redis_store import get_redis

    r = get_redis()
    if not r:
        return
    ver = deployment_version()
    role = resolve_role()
    r.setex("aihub:worker:heartbeat", 60, "1")
    r.setex(
        "aihub:worker:ready",
        60,
        f'{{"status":"ok","deployment_version":"{ver}","role":"{role}"}}',
    )


async def _heartbeat_loop() -> None:
    while True:
        try:
            _write_worker_heartbeat()
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(20)


def _session_factory():
    url = os.getenv("DATABASE_URL", "postgresql+asyncpg://aihub:aihub@localhost:5432/aihub")
    engine = create_async_engine(url, pool_pre_ping=True)
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def run_task(
    ctx: dict[str, Any],
    task_id: str,
    hub_id: str,
    user_id: str | None = None,
    trace_baggage: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Claim + execute via shared TaskService registry. Invalid user_id → fail closed."""
    import time as _time

    from ai_hub_core.observability.context import (
        attach_context,
        deployment_version,
        extract_from_mapping,
        reset_context,
    )
    from ai_hub_core.observability.errors import sanitize_error
    from ai_hub_core.observability.metrics import record_job
    from ai_hub_core.observability.tracing import end_span, start_span

    if not SHUTDOWN.accept_intake():
        return {
            "task_id": task_id,
            "hub_id": hub_id,
            "status": "deferred",
            "error": "worker_shutting_down",
            "retryable": True,
            "deployment_version": deployment_version(),
        }
    worker_id = f"arq:{ctx.get('job_id') or uuid.uuid4().hex[:8]}"
    baggage = dict(trace_baggage or {})
    baggage.setdefault("job_id", task_id)
    baggage.setdefault("tenant_id", hub_id)
    baggage.setdefault("actor_type", "worker")
    baggage.setdefault("service", "worker")
    tctx = extract_from_mapping(baggage)
    tctx.job_id = task_id
    tctx.tenant_id = hub_id
    tctx.service = "worker"
    tctx.actor_type = "worker"
    token = attach_context(tctx)
    span = start_span("worker.run_task", job_id=task_id, tenant_id=hub_id)
    t0 = _time.time()
    if not user_id:
        end_span(span, status="error")
        reset_context(token)
        return {
            "task_id": task_id,
            "hub_id": hub_id,
            "status": "failed",
            "error": "user_id_required",
            "trace_id": tctx.trace_id,
            "deployment_version": deployment_version(),
        }
    try:
        uid = uuid.UUID(str(user_id))
        tid = uuid.UUID(str(task_id))
    except ValueError:
        end_span(span, status="error")
        reset_context(token)
        return {
            "task_id": task_id,
            "hub_id": hub_id,
            "status": "failed",
            "error": "invalid_ids",
            "trace_id": tctx.trace_id,
            "deployment_version": deployment_version(),
        }

    SHUTDOWN.track(task_id)
    engine, factory = _session_factory()
    try:
        async with factory() as session:
            from ai_hub_core.rls import RlsContextError, set_hub_rls

            try:
                await set_hub_rls(session, hub_id)
            except (RlsContextError, ValueError) as exc:
                end_span(span, status="error")
                reset_context(token)
                return {
                    "task_id": task_id,
                    "hub_id": hub_id,
                    "status": "failed",
                    "error": "rls_context_failed",
                    "detail": str(exc),
                    "retryable": True,
                    "trace_id": tctx.trace_id,
                    "deployment_version": deployment_version(),
                }
            # Peek handler before claim — wrong pool must not burn attempts/leases.
            peek = await session.execute(
                select(Task).where(Task.id == tid, Task.hub_id == hub_id, Task.user_id == uid)
            )
            peek_task = peek.scalar_one_or_none()
            if peek_task is not None:
                handler_name = str((peek_task.checkpoint or {}).get("handler") or "")
                role = resolve_role()
                if not handler_allowed(handler_name, role=role):
                    await session.commit()
                    end_span(span, status="ok")
                    reset_context(token)
                    return {
                        "task_id": task_id,
                        "hub_id": hub_id,
                        "status": "rejected_wrong_pool",
                        "error": f"handler_not_allowed_for_role:{role}",
                        "handler": handler_name or None,
                        "retryable": True,
                        "note": "task_left_queued_for_correct_pool",
                        "trace_id": tctx.trace_id,
                        "deployment_version": deployment_version(),
                    }

            claimed = await TaskService.claim(
                session, task_id=tid, hub_id=hub_id, user_id=uid, worker_id=worker_id
            )
            if not claimed:
                result = await session.execute(
                    select(Task).where(Task.id == tid, Task.hub_id == hub_id, Task.user_id == uid)
                )
                existing = result.scalar_one_or_none()
                await session.commit()
                end_span(span, status="ok")
                reset_context(token)
                return {
                    "task_id": task_id,
                    "hub_id": hub_id,
                    "status": existing.status if existing else "failed",
                    "error": None if existing else "task_not_found_or_not_claimable",
                    "result": existing.result if existing else None,
                    "trace_id": tctx.trace_id,
                    "deployment_version": deployment_version(),
                }
            # Persist trace on checkpoint (safe fields only)
            cp = dict(claimed.checkpoint or {})
            cp["trace_id"] = tctx.trace_id
            cp["deployment_version"] = deployment_version()
            claimed.checkpoint = cp
            await session.commit()
            await TaskService.heartbeat(session, claimed, worker_id=worker_id)
            await session.commit()

            # Mid-flight lease heartbeat so handlers longer than AIHUB_TASK_LEASE_SEC survive.
            import asyncio

            stop_hb = asyncio.Event()

            async def _heartbeat_loop() -> None:
                interval = float(os.getenv("AIHUB_TASK_HEARTBEAT_SEC", "30"))
                while not stop_hb.is_set():
                    try:
                        await asyncio.wait_for(stop_hb.wait(), timeout=max(5.0, interval))
                        break
                    except TimeoutError:
                        pass
                    try:
                        eng2, factory2 = _session_factory()
                        try:
                            async with factory2() as hb_session:
                                from ai_hub_core.rls import set_hub_rls
                                from sqlalchemy import select as sa_select

                                await set_hub_rls(hb_session, hub_id)
                                row = (
                                    await hb_session.execute(
                                        sa_select(Task).where(Task.id == claimed.id)
                                    )
                                ).scalar_one_or_none()
                                if row is None:
                                    continue
                                await TaskService.heartbeat(
                                    hb_session, row, worker_id=worker_id
                                )
                                await hb_session.commit()
                        finally:
                            await eng2.dispose()
                    except Exception:  # noqa: BLE001 — best-effort; reconciliation recovers
                        pass

            hb_task = asyncio.create_task(_heartbeat_loop())
            try:
                done = await TaskService.execute_claimed(session, claimed, worker_id=worker_id)
                await session.commit()
            finally:
                stop_hb.set()
                hb_task.cancel()
                try:
                    await hb_task
                except asyncio.CancelledError:
                    pass
            handler = str((done.checkpoint or {}).get("handler") or "unknown")
            outcome = "success" if done.status == TaskStatus.COMPLETED.value else done.status
            record_job(
                handler=handler,
                outcome=outcome,
                latency_ms=(_time.time() - t0) * 1000,
                retries=int(done.attempts or 0),
                service="worker",
            )
            end_span(span, status="ok" if done.status == TaskStatus.COMPLETED.value else "error")
            reset_context(token)
            return {
                "task_id": task_id,
                "hub_id": hub_id,
                "status": done.status,
                "checkpoint": {
                    k: v
                    for k, v in (done.checkpoint or {}).items()
                    if k not in {"payload"}  # avoid prompt-like payload in worker return logs
                },
                "result": done.result,
                "cancel_requested": bool(done.cancel_requested),
                "cancel_mode": done.cancel_mode,
                "trace_id": tctx.trace_id,
                "deployment_version": deployment_version(),
            }
    except Exception as exc:  # noqa: BLE001
        # Leave lease; reconciliation recovers after expiry — do not fake COMPLETED
        _user, op = sanitize_error(exc, user_code="worker_error")
        record_job(handler="unknown", outcome="fail", latency_ms=(_time.time() - t0) * 1000)
        end_span(span, status="error")
        reset_context(token)
        return {
            "task_id": task_id,
            "hub_id": hub_id,
            "status": "failed",
            "error": f"worker_error:{type(exc).__name__}",
            "detail": op.detail,
            "retryable": True,
            "note": "lease_preserved_until_expiry",
            "trace_id": tctx.trace_id,
            "deployment_version": deployment_version(),
            "correlation_id": _user.correlation_id,
        }
    finally:
        SHUTDOWN.untrack(task_id)
        await engine.dispose()


async def extract_memory(ctx: dict[str, Any], conversation_id: str, hub_id: str) -> dict[str, Any]:
    """Not implemented — must not report success."""
    _ = ctx
    return {
        "conversation_id": conversation_id,
        "hub_id": hub_id,
        "extracted": 0,
        "ok": False,
        "status": "unimplemented",
        "error": "extract_memory_not_implemented",
    }


def _reconcile_hubs() -> list[str]:
    """Hubs to scan under fail-closed RLS (no cross-hub superuser sweep)."""
    raw = (os.getenv("AIHUB_RECONCILE_HUBS") or "").strip()
    if raw:
        return [h.strip() for h in raw.split(",") if h.strip()]
    hub = (os.getenv("HUB_ID") or "default").strip()
    return [hub] if hub else []


async def recover_stale_tasks(ctx: dict[str, Any]) -> dict[str, Any]:
    """Re-queue RUNNING tasks whose lease expired + dispatch outbox + anomaly scan.

    Runs **per hub** with ``app.hub_id`` set — required after fail-closed RLS.
    """
    _ = ctx
    from ai_hub_core.rls import RlsContextError, set_hub_rls

    hubs = _reconcile_hubs()
    if not hubs:
        return {"ok": False, "error": "no_reconcile_hubs", "recovered": 0}

    engine, factory = _session_factory()
    total_recovered = 0
    dispatch: dict[str, Any] = {}
    anomalies: dict[str, Any] = {}
    metrics: dict[str, Any] = {}
    nudged = 0
    try:
        for hub_id in hubs:
            async with factory() as session:
                try:
                    await set_hub_rls(session, hub_id)
                except (RlsContextError, ValueError) as exc:
                    return {
                        "ok": False,
                        "error": "rls_context_failed",
                        "hub_id": hub_id,
                        "detail": str(exc),
                    }
                recovered = await recover_expired_leases(session)
                total_recovered += len(recovered)
                for task in recovered:
                    if task.status == TaskStatus.RETRY.value:
                        from ai_hub_tasks.outbox import enqueue_outbox

                        await enqueue_outbox(
                            session,
                            hub_id=task.hub_id,
                            aggregate_id=str(task.id),
                            event_type="task.enqueue",
                            payload={
                                "task_id": str(task.id),
                                "hub_id": task.hub_id,
                                "user_id": str(task.user_id),
                            },
                        )
                await session.commit()

            async with factory() as session2:
                await set_hub_rls(session2, hub_id)
                dispatch = await dispatch_outbox_to_arq(session2, enqueue_fn=enqueue_task_job)
                await session2.commit()

            async with factory() as session3:
                await set_hub_rls(session3, hub_id)
                anomalies = await scan_anomalies(session3)
                metrics = await collect_job_metrics(session3)
                try:
                    from ai_hub_core.observability.metrics import (
                        set_queue_gauges,
                        set_worker_leases,
                    )

                    by_st = metrics.get("tasks_by_status") or {}
                    set_queue_gauges(
                        oldest_age_sec=float((metrics.get("queue_age_max") or 0)),
                        depth=int(by_st.get("queued", 0)) + int(by_st.get("retry", 0)),
                        service="worker",
                    )
                    set_worker_leases(active=int(by_st.get("running", 0)), service="worker")
                except Exception:  # noqa: BLE001
                    pass

            async with factory() as session4:
                await set_hub_rls(session4, hub_id)
                due = await fair_pick_queued(session4, limit=20, now=time.time())
                for task in due:
                    from ai_hub_tasks.outbox import enqueue_outbox

                    await enqueue_outbox(
                        session4,
                        hub_id=task.hub_id,
                        aggregate_id=str(task.id),
                        event_type="task.enqueue",
                        payload={
                            "task_id": str(task.id),
                            "hub_id": task.hub_id,
                            "user_id": str(task.user_id),
                        },
                    )
                    nudged += 1
                await session4.commit()

        return {
            "ok": True,
            "hubs": hubs,
            "recovered": total_recovered,
            "dispatch": dispatch,
            "anomalies": anomalies,
            "metrics": metrics,
            "fair_nudged": nudged,
        }
    finally:
        await engine.dispose()


async def startup(ctx: dict[str, Any]) -> None:
    from ai_hub_core.config import get_settings
    from ai_hub_core.observability.context import deployment_version
    from ai_hub_core.tenancy import assert_shared_topology_allowed, production_profile

    from ai_hub_worker.health_http import start_health_http, update_health_state
    from ai_hub_worker.package_requirements import register_role_handlers
    from ai_hub_worker.roles import resolve_role

    settings = get_settings()
    assert_shared_topology_allowed(settings)
    role = resolve_role()
    # Fail closed: roles that claim integration/coding handlers must import packages.
    handler_meta = register_role_handlers(role=role)
    if (
        settings.database_url.startswith("postgresql")
        and settings.enforce_app_db_role
        and production_profile()
        and os.getenv("AIHUB_SKIP_DB_ROLE_PREFLIGHT", "").lower() not in {"1", "true", "yes"}
    ):
        from ai_hub_core.db_preflight import assert_runtime_database_role

        await assert_runtime_database_role(settings.database_url, production=True)

    ver = deployment_version()
    health_port = start_health_http(role=role)
    update_health_state(ready=True, role=role, deployment_version=ver)

    ctx["ready"] = True
    ctx["worker_role"] = role
    ctx["health_port"] = health_port
    ctx["capabilities"] = {
        "run_task": True,
        "extract_memory": False,
        "recover_stale_tasks": True,
        "outbox_dispatch": True,
        "reconciliation": True,
        **handler_meta,
    }
    global _HEARTBEAT_TASK
    try:
        # Liveness: process heartbeat (not blocked by provider outages)
        # Readiness: worker accepts jobs (cleared on shutdown)
        _write_worker_heartbeat()
        if _HEARTBEAT_TASK is None or _HEARTBEAT_TASK.done():
            _HEARTBEAT_TASK = asyncio.create_task(_heartbeat_loop())
    except Exception:  # noqa: BLE001
        pass


async def shutdown(ctx: dict[str, Any]) -> None:
    _ = ctx
    from ai_hub_worker.health_http import stop_health_http, update_health_state

    global _HEARTBEAT_TASK
    if _HEARTBEAT_TASK is not None:
        _HEARTBEAT_TASK.cancel()
        _HEARTBEAT_TASK = None
    update_health_state(ready=False)
    try:
        from ai_hub_core.redis_store import get_redis

        r = get_redis()
        if r:
            r.delete("aihub:worker:ready")
    except Exception:  # noqa: BLE001
        pass
    stop_health_http()
    await SHUTDOWN.drain(timeout_sec=float(os.getenv("AIHUB_WORKER_DRAIN_SEC", "30")))


def _build_worker_settings() -> type:
    """Compose ARQ settings for AIHUB_WORKER_ROLE without duplicating handlers."""
    from ai_hub_worker.roles import cron_enabled, resolve_role, select_functions

    role = resolve_role()
    selected = select_functions([run_task, extract_memory, recover_stale_tasks], role=role)
    selected_cron: list = []
    if cron_enabled(role=role):
        selected_cron = [
            cron(
                recover_stale_tasks,
                minute={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55},
                unique=True,
            ),  # type: ignore[arg-type]
        ]

    class WorkerSettings:
        functions = selected
        on_startup = startup
        on_shutdown = shutdown
        redis_settings = RedisSettings.from_dsn(os.getenv("REDIS_URL", "redis://localhost:6379/0"))
        cron_jobs = selected_cron
        worker_role = role

    return WorkerSettings


WorkerSettings = _build_worker_settings()
