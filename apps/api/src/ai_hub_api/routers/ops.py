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
from ai_hub_ops.security import DLQ, verify_ops_webhook
from ai_hub_ops.workflow import IncidentWorkflow, simulate_scenario
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from ai_hub_api.deps import AuthContext, get_current_user, require_roles

router = APIRouter(tags=["ops"])

_WORKFLOWS: dict[str, IncidentWorkflow] = {}


def _wf(hub_id: str) -> IncidentWorkflow:
    if hub_id not in _WORKFLOWS:
        _WORKFLOWS[hub_id] = IncidentWorkflow(hub_id=hub_id)
    return _WORKFLOWS[hub_id]


def _ops_secret() -> str:
    return os.getenv("AIHUB_OPS_WEBHOOK_SECRET", "mock")


class SimulateIn(BaseModel):
    scenario: str
    health: dict[str, Any] | None = None


class KillSwitchIn(BaseModel):
    enabled: bool
    reason: str = ""


class ApproveIn(BaseModel):
    incident_id: str
    approved: bool = True
    runbook_params: dict[str, Any] = Field(default_factory=dict)


@router.get("/api/v1/ops/runbooks")
async def runbooks_catalog(ctx: AuthContext = Depends(get_current_user)) -> list[dict]:
    _ = ctx
    return list_runbooks()


@router.get("/api/v1/ops/incidents")
async def list_incidents(ctx: AuthContext = Depends(get_current_user)) -> list[dict]:
    return _wf(ctx.hub_id).list_incidents()


@router.get("/api/v1/ops/incidents/{incident_id}")
async def get_incident(incident_id: str, ctx: AuthContext = Depends(get_current_user)) -> dict:
    out = _wf(ctx.hub_id).get(incident_id)
    if not out:
        raise HTTPException(404, "incident not found")
    return out


@router.post("/api/v1/ops/incidents/{incident_id}/cancel")
async def cancel_incident(
    incident_id: str,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN, Role.MEMBER)),
) -> dict:
    return _wf(ctx.hub_id).cancel(incident_id)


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
) -> dict:
    """Run acceptance simulation (dev/admin). Not for production traffic."""
    if os.getenv("AIHUB_OPS_SIMULATIONS", "1").lower() in {"0", "false", "no"}:
        raise HTTPException(403, "simulations disabled")
    kwargs: dict[str, Any] = {}
    if body.health is not None:
        kwargs["health"] = body.health
    out = simulate_scenario(body.scenario, hub_id=ctx.hub_id, **kwargs)
    # Merge sim workflow into hub workflow store for inspection
    sim_wf: IncidentWorkflow = out["workflow"]
    hub_wf = _wf(ctx.hub_id)
    hub_wf.incidents.update(sim_wf.incidents)
    return {"scenario": body.scenario, "result": out["incident"]}


@router.post("/api/v1/ops/webhooks/{source}")
async def ingest_webhook(
    source: str,
    request: Request,
    hub_id: str = Query(...),
    x_hub_ops_timestamp: str | None = Header(default=None, alias="X-Hub-Ops-Timestamp"),
) -> dict:
    """Public webhook ingest — signature + replay + rate limit + normalize."""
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

    result = _wf(hub_id).receive_event(event, ctx={"health": payload.get("_health") or {}})
    return result
