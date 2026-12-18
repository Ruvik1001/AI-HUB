"""Observability: trace propagation, sanitize, cardinality, alerts, cost."""

from __future__ import annotations

import os
import time

import pytest

os.environ.setdefault("AIHUB_DEPLOYMENT_VERSION", "test-deploy-1")

from ai_hub_core.observability.alerts import ALERTS, AlertRule, MaintenanceWindow
from ai_hub_core.observability.context import (
    TraceContext,
    attach_context,
    extract_from_headers,
    extract_from_mapping,
    inject_headers,
    inject_mapping,
    reset_context,
)
from ai_hub_core.observability.cost import CostEvent, recent_cost_events, record_cost
from ai_hub_core.observability.errors import sanitize_error
from ai_hub_core.observability.logging import structured_log
from ai_hub_core.observability.metrics import (
    FORBIDDEN_LABEL_KEYS,
    METRICS,
    record_artifact,
    record_http,
    record_integration_sync,
    record_job,
    record_tool,
    set_mcp_health,
)
from ai_hub_core.observability.sanitize import sanitize_attributes, scrub_text
from ai_hub_core.observability.tracing import clear_spans_for_tests, recent_spans, span_scope


def test_sanitize_strips_secrets_and_prompts():
    attrs = sanitize_attributes(
        {
            "api_key": "sk-secret",
            "prompt": "system: do evil",
            "tool_output": "raw bytes",
            "tenant_id": "hub1",
            "provider": "mock",
        }
    )
    assert attrs["api_key"] == "[REDACTED]"
    assert attrs["prompt"] == "[REDACTED]"
    assert attrs["tool_output"] == "[REDACTED]"
    assert attrs["tenant_id"] == "hub1"
    assert "sk-secret" not in scrub_text("Authorization: Bearer sk-secret")


def test_trace_header_roundtrip():
    ctx = TraceContext(tenant_id="hub", job_id="job-1", actor_type="user", service="api")
    headers: dict[str, str] = {}
    inject_headers(headers, ctx)
    assert "x-trace-id" in headers
    assert "traceparent" in headers
    restored = extract_from_headers(headers)
    assert restored.trace_id == ctx.trace_id


def test_arq_baggage_mapping():
    ctx = TraceContext(tenant_id="hub", job_id="t1", actor_type="system")
    bag: dict = {}
    inject_mapping(bag, ctx)
    again = extract_from_mapping(bag)
    assert again.trace_id == ctx.trace_id
    assert again.job_id == "t1"
    assert again.tenant_id == "hub"


def test_span_chain_same_trace():
    clear_spans_for_tests()
    with span_scope("api") as root:
        token = attach_context(root.ctx)
        with span_scope("worker") as child:
            assert child.ctx.trace_id == root.ctx.trace_id
            assert child.ctx.parent_span_id == root.ctx.span_id
        reset_context(token)
    spans = recent_spans(trace_id=root.ctx.trace_id)
    assert len(spans) >= 2


def test_metrics_forbid_tenant_labels():
    record_http(method="GET", route_class="health", status_code=200, latency_ms=12)
    with METRICS._lock:
        METRICS.http_requests.inc({"tenant_id": "evil", "status_class": "2xx", "service": "api"})
    text = METRICS.prometheus_text()
    assert "tenant_id" not in text
    assert "aihub_http_requests_total" in text
    assert "aihub_http_latency_ms_avg" in text
    for key in FORBIDDEN_LABEL_KEYS:
        assert f"{key}=" not in text
    record_job(handler="echo", outcome="success", latency_ms=5, retries=1)
    record_tool(tool_class="mcp", outcome="success")
    record_artifact(outcome="success", latency_ms=3)
    record_integration_sync(outcome="deduped", provider="github")
    set_mcp_health(healthy=True)
    text2 = METRICS.prometheus_text()
    assert "aihub_tool_calls_total" in text2
    assert "aihub_artifact_renders_total" in text2
    assert "aihub_integration_sync_total" in text2
    assert "aihub_mcp_health" in text2


def test_structured_json_log_redacts_secrets():
    ctx = TraceContext(tenant_id="hub", job_id="job-1", actor_type="user", service="api")
    token = attach_context(ctx)
    try:
        payload = structured_log(
            "info",
            "Bearer sk-secret happened",
            event="test_event",
            incident_id="inc-9",
            api_key="sk-leak",
            prompt="do not log",
        )
        assert payload["trace_id"] == ctx.trace_id
        assert payload["job_id"] == "job-1"
        assert payload["incident_id"] == "inc-9"
        assert "sk-secret" not in payload["msg"]
        assert payload["attrs"]["api_key"] == "[REDACTED]"
        assert payload["attrs"]["prompt"] == "[REDACTED]"
    finally:
        reset_context(token)


def test_slo_insufficient_data_and_burn():
    from ai_hub_core.observability.slo import evaluate_slo_snapshot, slo_report

    empty = evaluate_slo_snapshot(
        {"http_requests": {}, "jobs_total": {}, "artifact_renders": {}}
    )
    assert all(c.ok is None and c.note == "insufficient_data" for c in empty)

    # Synthetic burn: many 5xx
    http = {}
    for i in range(25):
        key = (("method", "GET"), ("route_class", "api"), ("service", "api"), ("status_class", "5xx"))
        http[key] = http.get(key, 0) + 1
    burning = evaluate_slo_snapshot(
        {"http_requests": http, "jobs_total": {}, "artifact_renders": {}}
    )
    api = next(c for c in burning if c.id == "api_availability")
    assert api.ok is False
    assert api.observed is not None and api.observed < 0.99
    rep = slo_report(burning)
    assert "api_availability" in rep["burning"]


def test_user_vs_operator_error():
    ctx = TraceContext()
    token = attach_context(ctx)
    try:
        user, op = sanitize_error(RuntimeError("Bearer sk-leak-token boom"))
        assert user.trace_id == ctx.trace_id
        assert "sk-leak-token" not in user.message
        assert "sk-leak-token" not in op.detail
        assert op.deployment_version
    finally:
        reset_context(token)


def test_alert_dedup_and_maintenance():
    ALERTS.rules = [
        AlertRule(
            id="api_5xx_rate_high",
            severity="critical",
            summary="5xx",
            expr="x",
            runbook="docs/operations/runbooks/api-5xx.md",
            labels={"service": "api"},
        )
    ]
    ALERTS._fired.clear()
    ALERTS.windows = [
        MaintenanceWindow(
            id="m1",
            starts_at=time.time() - 10,
            ends_at=time.time() + 3600,
            match_labels={"service": "api"},
            reason="deploy",
        )
    ]
    assert ALERTS.fire("api_5xx_rate_high", labels={"service": "api"}) is None
    ALERTS.windows = []
    a1 = ALERTS.fire("api_5xx_rate_high", labels={"service": "api"})
    a2 = ALERTS.fire("api_5xx_rate_high", labels={"service": "api"})
    assert a1 is not None and a2 is not None
    assert a1.fingerprint == a2.fingerprint
    assert a2.count >= 2
    assert a1.runbook.endswith("api-5xx.md")
    assert "pager" in ALERTS.route("critical")


def test_cost_event_provider_metric_only():
    record_cost(
        CostEvent(
            provider="mock",
            tokens_in=10,
            tokens_out=5,
            cost_usd=0.01,
            tenant_id="hub-a",
            job_id="job-9",
        )
    )
    events = recent_cost_events(tenant_id="hub-a")
    assert events
    assert events[-1]["tenant_id"] == "hub-a"
    prom = METRICS.prometheus_text()
    assert "aihub_cost_usd_total" in prom
    assert "hub-a" not in prom
    assert "job-9" not in prom


@pytest.mark.asyncio
async def test_health_metrics_http():
    import ai_hub_core.db as db_mod
    from ai_hub_core.db import Base
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import StaticPool

    eng = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_mod._engine = eng
    db_mod._session_factory = async_sessionmaker(eng, expire_on_commit=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    from ai_hub_api.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        live = await ac.get("/livez")
        assert live.status_code == 200
        assert live.json().get("deployment_version")
        startup = await ac.get("/startup")
        assert startup.status_code == 200
        assert startup.json().get("status") == "ok"
        assert "db" in startup.json().get("checks", {})
        health = await ac.get("/health")
        assert health.status_code == 200
        assert health.headers.get("x-trace-id") or health.headers.get("X-Trace-Id")
        assert health.headers.get("x-deployment-version") or health.headers.get("X-Deployment-Version")
        metrics = await ac.get("/metrics")
        assert metrics.status_code == 200
        assert "aihub_process_uptime_seconds" in metrics.text
        snap = await ac.get("/api/v1/observability/snapshot")
        assert snap.status_code == 200
        body = snap.json()
        assert "slo" in body
        assert "checks" in body["slo"]
        assert "burning" in body["slo"]
        ids = {c["id"] for c in body["slo"]["checks"]}
        assert "connector_delivery" in ids
        assert "queue_freshness" in ids
    await eng.dispose()
    db_mod._engine = None
    db_mod._session_factory = None


def test_incident_public_includes_ops_fields():
    from ai_hub_ops.schema import IncidentRecord, IncidentSeverity, IncidentStatus

    inc = IncidentRecord(
        id="i1",
        hub_id="h",
        service="api",
        environment="dev",
        status=IncidentStatus.TRIAGED,
        severity=IncidentSeverity.MAJOR,
        title="5xx",
        correlation_key="c1",
        evidence=[{"id": "e1", "ref": "trace:abc"}],
        runbook_id="docs/operations/runbooks/api-5xx.md",
        meta={
            "related_deploys": ["test-deploy-1"],
            "affected_projects": ["p1"],
            "suggested_action": "rollback",
            "final_resolution": None,
        },
    )
    pub = inc.to_public()
    assert pub["related_deploys"] == ["test-deploy-1"]
    assert pub["affected_projects"] == ["p1"]
    assert pub["suggested_action"] == "rollback"
    assert "trace:abc" in pub["evidence_refs"]
