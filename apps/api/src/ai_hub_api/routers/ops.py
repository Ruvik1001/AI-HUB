"""Ops / Incidents API — telemetry ingest, runbooks, kill switch, simulations."""

from __future__ import annotations

import json
import os
import time
from typing import Any

from ai_hub_core.models import Role
from ai_hub_ops.circuit import kill_switch_status, set_kill_switch
from ai_hub_ops.ingest import (
    normalize_alertmanager,
    normalize_ci_deploy,
    normalize_otel,
    normalize_sentry,
    normalize_simulation,
)
from ai_hub_ops.runbooks import list_runbooks
from ai_hub_ops.schema import TelemetrySource
from ai_hub_ops.security import DLQ, check_and_mark_delivery, verify_ops_webhook
from ai_hub_ops.store import (
    list_incidents_db,
    load_incident,
    load_open_incidents,
    try_mark_delivery,
    upsert_incident,
)
from ai_hub_ops.workflow import IncidentWorkflow, simulate_scenario
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db, require_roles

router = APIRouter(tags=["ops"])

_WORKFLOWS: dict[str, IncidentWorkflow] = {}
_HYDRATED: set[str] = set()


def _wf(hub_id: str) -> IncidentWorkflow:
    if hub_id not in _WORKFLOWS:
        _WORKFLOWS[hub_id] = IncidentWorkflow(hub_id=hub_id)
    return _WORKFLOWS[hub_id]


async def _hydrate(session: AsyncSession, hub_id: str) -> IncidentWorkflow:
    wf = _wf(hub_id)
    if hub_id not in _HYDRATED:
        open_rows = await load_open_incidents(session, hub_id=hub_id)
        wf.hydrate(open_rows)
        _HYDRATED.add(hub_id)
    return wf


async def _persist_dirty(session: AsyncSession, wf: IncidentWorkflow) -> None:
    for inc in wf.take_dirty():
        await upsert_incident(session, hub_id=wf.hub_id, incident=inc)


def _ops_secret() -> str:
    return os.getenv("AIHUB_OPS_WEBHOOK_SECRET", "mock")


class SimulateIn(BaseModel):
    scenario: str
    health: dict[str, Any] | None = None


class KillSwitchIn(BaseModel):
    enabled: bool
    reason: str = ""


class ApproveIn(BaseModel):
    approved: bool = True
    runbook_params: dict[str, Any] = Field(default_factory=dict)
    health: dict[str, Any] | None = None


@router.get("/api/v1/ops/runbooks")
async def runbooks_catalog(ctx: AuthContext = Depends(get_current_user)) -> list[dict]:
    _ = ctx
    return list_runbooks()


@router.get("/api/v1/ops/incidents")
async def list_incidents(
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    wf = await _hydrate(session, ctx.hub_id)
    # Prefer DB SoT for list (survives restart); merge hot cache
    db_rows = await list_incidents_db(session, hub_id=ctx.hub_id)
    by_id = {r.id: r.to_public() for r in db_rows}
    for i in wf.list_incidents():
        by_id[i["id"]] = i
    return list(by_id.values())


@router.get("/api/v1/ops/incidents/{incident_id}")
async def get_incident(
    incident_id: str,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    wf = await _hydrate(session, ctx.hub_id)
    out = wf.get(incident_id)
    if out:
        return out
    row = await load_incident(session, hub_id=ctx.hub_id, incident_id=incident_id)
    if not row:
        raise HTTPException(404, "incident not found")
    wf.incidents[row.id] = row
    return row.to_public()


@router.post("/api/v1/ops/incidents/{incident_id}/cancel")
async def cancel_incident(
    incident_id: str,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN, Role.MEMBER)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    wf = await _hydrate(session, ctx.hub_id)
    out = wf.cancel(incident_id)
    await _persist_dirty(session, wf)
    await session.commit()
    return out


@router.post("/api/v1/ops/incidents/{incident_id}/approve")
async def approve_incident(
    incident_id: str,
    body: ApproveIn,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Human approval for L3/L4 / approval-gated runbooks — policy ceiling still applies."""
    wf = await _hydrate(session, ctx.hub_id)
    if incident_id not in wf.incidents:
        row = await load_incident(session, hub_id=ctx.hub_id, incident_id=incident_id)
        if row:
            wf.incidents[row.id] = row
    ctx_data: dict[str, Any] = {}
    if body.health is not None:
        ctx_data["health"] = body.health
    out = wf.approve(
        incident_id,
        approved=body.approved,
        ctx=ctx_data,
        runbook_params=body.runbook_params,
    )
    if out.get("error") == "not_found":
        raise HTTPException(404, "incident not found")
    await _persist_dirty(session, wf)
    await session.commit()
    return out


@router.get("/api/v1/ops/kill-switch")
async def get_kill_switch(ctx: AuthContext = Depends(get_current_user)) -> dict:
    _ = ctx
    return kill_switch_status()


@router.post("/api/v1/ops/kill-switch")
async def post_kill_switch(
    body: KillSwitchIn,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
) -> dict:
    _ = ctx
    return set_kill_switch(enabled=body.enabled, reason=body.reason)


@router.get("/api/v1/ops/dead-letter")
async def dead_letter(
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
) -> list[dict]:
    _ = ctx
    return list(DLQ.items[-100:])


@router.post("/api/v1/ops/simulate")
async def simulate(
    body: SimulateIn,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Run acceptance simulation (dev/admin). Not for production traffic."""
    if os.getenv("AIHUB_OPS_SIMULATIONS", "1").lower() in {"0", "false", "no"}:
        raise HTTPException(403, "simulations disabled")
    kwargs: dict[str, Any] = {}
    if body.health is not None:
        kwargs["health"] = body.health
    out = simulate_scenario(body.scenario, hub_id=ctx.hub_id, **kwargs)
    sim_wf: IncidentWorkflow = out["workflow"]
    hub_wf = await _hydrate(session, ctx.hub_id)
    hub_wf.incidents.update(sim_wf.incidents)
    for inc in sim_wf.incidents.values():
        hub_wf.mark_dirty(inc.id)
        await upsert_incident(session, hub_id=ctx.hub_id, incident=inc)
    await session.commit()
    return {"scenario": body.scenario, "result": out["incident"]}


@router.post("/api/v1/ops/webhooks/{source}")
async def ingest_webhook(
    source: str,
    request: Request,
    hub_id: str = Query(...),
    session: AsyncSession = Depends(get_db),
    x_hub_ops_timestamp: str | None = Header(default=None, alias="X-Hub-Ops-Timestamp"),
) -> dict:
    """Public webhook ingest — signature + replay + rate limit + normalize + persist."""
    body = await request.body()
    headers = {k: v for k, v in request.headers.items()}
    ts = float(x_hub_ops_timestamp) if x_hub_ops_timestamp else time.time()
    ok, reason = verify_ops_webhook(
        source=source,
        headers=headers,
        body=body,
        secret=_ops_secret(),
        timestamp_sec=ts,
    )
    if not ok:
        raise HTTPException(401, reason)

    try:
        payload = json.loads(body.decode() or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(400, "invalid_json") from exc

    delivery_id = (
        headers.get("X-Hub-Delivery")
        or headers.get("Sentry-Hook-Resource")
        or headers.get("X-GitHub-Delivery")
        or payload.get("id")
        or f"{source}-{int(time.time()*1000)}"
    )
    delivery_id = str(delivery_id)

    src = source.lower()
    if src == "sentry":
        event = normalize_sentry(payload, delivery_id=delivery_id)
    elif src == "otel":
        event = normalize_otel(payload, delivery_id=delivery_id)
    elif src == "alertmanager":
        event = normalize_alertmanager(payload, delivery_id=delivery_id)
    elif src in {"github_actions", "github"}:
        event = normalize_ci_deploy(payload, delivery_id=delivery_id, source=TelemetrySource.GITHUB_ACTIONS)
    elif src in {"gitlab_ci", "gitlab"}:
        event = normalize_ci_deploy(payload, delivery_id=delivery_id, source=TelemetrySource.GITLAB_CI)
    elif src == "simulation":
        event = normalize_simulation(str(payload.get("scenario") or "transient_5xx"))
    else:
        raise HTTPException(404, "unknown_source")

    # Durable dedup (PG) + in-process cache
    is_new = await try_mark_delivery(
        session,
        hub_id=hub_id,
        source=event.source.value,
        delivery_id=event.delivery_id,
        event_type=event.event_type,
        service=event.service,
        environment=event.environment,
        payload_meta={"title": event.title[:200]},
    )
    if not is_new:
        await session.commit()
        return {"status": "duplicate", "delivery_id": event.delivery_id}
    # Align in-memory dedup so workflow skip_dedup path isn't double-marked incorrectly
    check_and_mark_delivery(event.source.value, event.delivery_id)

    wf = await _hydrate(session, hub_id)
    result = wf.receive_event(
        event,
        ctx={"health": payload.get("_health") or {}},
        skip_dedup=True,  # already durable-deduped
    )
    await _persist_dirty(session, wf)
    await session.commit()
    return result
