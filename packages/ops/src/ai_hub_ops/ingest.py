"""Normalize Sentry / OTel / Alertmanager / CI deploy webhooks → TelemetryEvent."""

from __future__ import annotations

import hashlib
import time
from typing import Any

from ai_hub_ops.schema import TelemetryEvent, TelemetrySource


def _fp(*parts: str) -> str:
    raw = "|".join(parts).encode()
    return hashlib.sha256(raw).hexdigest()[:32]


def normalize_sentry(payload: dict[str, Any], *, delivery_id: str) -> TelemetryEvent:
    data = payload.get("data") or payload
    event = data.get("event") or data
    issue = data.get("issue") or {}
    title = str(event.get("title") or issue.get("title") or payload.get("action") or "sentry")
    release = (event.get("release") or issue.get("firstRelease") or {}).get("version") if isinstance(
        event.get("release"), dict
    ) else event.get("release")
    service = str(
        (event.get("tags") or {}).get("server_name")
        or (event.get("tags") or {}).get("service")
        or payload.get("project")
        or "unknown"
    )
    env = str((event.get("tags") or {}).get("environment") or payload.get("environment") or "prod")
    fingerprint = _fp("sentry", str(issue.get("id") or event.get("event_id") or title), env)
    return TelemetryEvent(
        source=TelemetrySource.SENTRY,
        delivery_id=delivery_id,
        event_type=str(payload.get("action") or "issue"),
        service=service,
        environment=env,
        title=title[:300],
        message=str(event.get("message") or "")[:2000],
        fingerprint=fingerprint,
        severity_hint=str(event.get("level") or issue.get("level") or "error"),
        occurred_at=time.time(),
        trace_id=(event.get("contexts") or {}).get("trace", {}).get("trace_id")
        if isinstance(event.get("contexts"), dict)
        else None,
        release=str(release) if release else None,
        labels={"kind": "error"},
        evidence=[{"id": f"sentry:{delivery_id}", "type": "sentry_event", "title": title}],
        raw_meta={"keys": sorted(payload.keys())[:30]},
    )


def normalize_otel(payload: dict[str, Any], *, delivery_id: str) -> TelemetryEvent:
    """Accept a simplified OTel export or Hub-normalized span/log bundle."""
    resource = payload.get("resource") or {}
    service = str(resource.get("service.name") or payload.get("service") or "unknown")
    env = str(resource.get("deployment.environment") or payload.get("environment") or "prod")
    span = payload.get("span") or payload.get("log") or payload
    name = str(span.get("name") or span.get("body") or "otel")
    trace_id = str(span.get("traceId") or span.get("trace_id") or "")
    fingerprint = _fp("otel", service, name, trace_id or delivery_id)
    return TelemetryEvent(
        source=TelemetrySource.OTEL,
        delivery_id=delivery_id,
        event_type=str(payload.get("signal") or "span"),
        service=service,
        environment=env,
        title=name[:300],
        message=str(span.get("status") or span.get("severityText") or "")[:2000],
        fingerprint=fingerprint,
        severity_hint=str(span.get("severity") or "info"),
        occurred_at=time.time(),
        trace_id=trace_id or None,
        labels={"kind": "trace" if "span" in payload else "log"},
        evidence=[{"id": f"otel:{delivery_id}", "type": "otel", "trace_id": trace_id}],
        raw_meta={"keys": sorted(payload.keys())[:30]},
    )


def normalize_alertmanager(payload: dict[str, Any], *, delivery_id: str) -> TelemetryEvent:
    alerts = payload.get("alerts") or [payload]
    alert = alerts[0] if alerts else {}
    labels = dict(alert.get("labels") or {})
    annotations = dict(alert.get("annotations") or {})
    alertname = str(labels.get("alertname") or "Alert")
    service = str(labels.get("service") or labels.get("job") or "unknown")
    env = str(labels.get("env") or labels.get("environment") or "prod")
    fingerprint = str(alert.get("fingerprint") or _fp("am", alertname, service, env))
    return TelemetryEvent(
        source=TelemetrySource.ALERTMANAGER,
        delivery_id=delivery_id,
        event_type=alertname,
        service=service,
        environment=env,
        title=str(annotations.get("summary") or alertname)[:300],
        message=str(annotations.get("description") or "")[:2000],
        fingerprint=fingerprint,
        severity_hint=str(labels.get("severity") or "warning"),
        occurred_at=time.time(),
        labels={**{k: str(v) for k, v in labels.items()}, "kind": "alert"},
        evidence=[
            {
                "id": f"am:{fingerprint}",
                "type": "alert",
                "alertname": alertname,
                "status": alert.get("status"),
            }
        ],
        raw_meta={"alert_count": len(alerts)},
    )


def normalize_ci_deploy(payload: dict[str, Any], *, delivery_id: str, source: TelemetrySource) -> TelemetryEvent:
    """GitHub Actions / GitLab CI deployment events."""
    if source == TelemetrySource.GITHUB_ACTIONS:
        workflow = payload.get("workflow_run") or payload.get("check_run") or payload
        repo = (payload.get("repository") or {}).get("full_name") or "unknown"
        name = str(workflow.get("name") or workflow.get("display_title") or "deploy")
        conclusion = str(workflow.get("conclusion") or workflow.get("status") or "")
        env = str((payload.get("deployment") or {}).get("environment") or "prod")
        service = str((payload.get("repository") or {}).get("name") or "api")
        event_type = "DeployFailed" if conclusion in {"failure", "cancelled"} else "DeploySucceeded"
        fingerprint = _fp("gha", str(workflow.get("id") or delivery_id), conclusion)
        return TelemetryEvent(
            source=source,
            delivery_id=delivery_id,
            event_type=event_type,
            service=service,
            environment=env,
            title=f"{name} @ {repo}: {conclusion or 'running'}",
            message=str(workflow.get("html_url") or "")[:500],
            fingerprint=fingerprint,
            severity_hint="error" if conclusion == "failure" else "info",
            release=str(workflow.get("head_sha") or "")[:12] or None,
            labels={"kind": "deploy", "conclusion": conclusion, "repo": str(repo)},
            evidence=[{"id": f"gha:{delivery_id}", "type": "deploy", "conclusion": conclusion}],
            raw_meta={"keys": sorted(payload.keys())[:20]},
        )
    # GitLab
    proj = payload.get("project") or {}
    status = str(payload.get("status") or payload.get("build_status") or "")
    service = str(proj.get("name") or "api")
    env = str(payload.get("environment") or "prod")
    event_type = "DeployFailed" if status in {"failed", "canceled"} else "DeploySucceeded"
    fingerprint = _fp("gl", str(payload.get("build_id") or delivery_id), status)
    return TelemetryEvent(
        source=source,
        delivery_id=delivery_id,
        event_type=event_type,
        service=service,
        environment=env,
        title=f"GitLab job {payload.get('build_name') or ''}: {status}",
        fingerprint=fingerprint,
        severity_hint="error" if status == "failed" else "info",
        labels={"kind": "deploy", "conclusion": status},
        evidence=[{"id": f"gl:{delivery_id}", "type": "deploy", "status": status}],
        raw_meta={},
    )


def normalize_simulation(scenario: str, *, service: str = "api", environment: str = "prod") -> TelemetryEvent:
    mapping = {
        "transient_5xx": ("Transient5xx", "warning", "5xx spike (transient)"),
        "bad_deploy": ("DeployFailed", "error", "Bad deploy detected"),
        "db_unavailable": ("DBUnavailable", "critical", "Database unavailable"),
        "dependency_timeout": ("DependencyTimeout", "warning", "Upstream timeout"),
        "noisy_alert": ("NoisyAlert", "info", "CPU blip"),
        "missing_telemetry": ("MissingTelemetry", "warning", "No metrics for service"),
        "failed_rollback": ("RollbackFailed", "error", "Rollback did not restore SLO"),
    }
    et, hint, title = mapping.get(scenario, ("Unknown", "info", scenario))
    fp = "noisy-cpu-spike" if scenario == "noisy_alert" else _fp("sim", scenario, service, environment)
    return TelemetryEvent(
        source=TelemetrySource.SIMULATION,
        delivery_id=f"sim-{scenario}-{int(time.time()*1000)}",
        event_type=et,
        service=service,
        environment=environment,
        title=title,
        fingerprint=fp,
        severity_hint=hint,
        occurred_at=time.time(),
        labels={"kind": "simulation", "scenario": scenario},
        evidence=[{"id": f"sim:{scenario}", "type": "simulation", "scenario": scenario}],
        raw_meta={"scenario": scenario},
    )
