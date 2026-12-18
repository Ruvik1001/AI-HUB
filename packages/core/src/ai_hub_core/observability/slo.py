"""Baseline SLO evaluation from in-process metrics snapshots.

Targets match ``docs/operations/OBSERVABILITY_AND_SLO.md``. Never invents
production 99.99% — returns ``insufficient_data`` when sample size is too small.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# Initial targets from OBSERVABILITY_AND_SLO.md (revise after prod windows)
API_AVAILABILITY_TARGET = 0.99
JOB_SUCCESS_TARGET = 0.95
ARTIFACT_SUCCESS_TARGET = 0.90
INTEGRATION_DELIVERY_TARGET = 0.99
QUEUE_FRESHNESS_TARGET_SEC = 900.0  # oldest queued age SLO (soft)
MIN_HTTP_SAMPLES = 20
MIN_JOB_SAMPLES = 10
MIN_ARTIFACT_SAMPLES = 5
MIN_INTEGRATION_SAMPLES = 10


@dataclass(frozen=True)
class SloCheck:
    id: str
    ok: bool | None  # None = insufficient_data
    observed: float | None
    target: float
    samples: int
    note: str


def _sum_counter(values: dict[tuple, float], *, key_pred) -> float:
    total = 0.0
    for key, val in values.items():
        labels = dict(key) if isinstance(key, tuple) else {}
        if key_pred(labels):
            total += float(val)
    return total


def evaluate_slo_snapshot(snap: dict[str, Any] | None = None) -> list[SloCheck]:
    """Evaluate baseline SLOs against a metrics ``snapshot()`` dict."""
    from ai_hub_core.observability.metrics import METRICS

    data = snap if snap is not None else METRICS.snapshot()
    http = data.get("http_requests") or {}
    jobs = data.get("jobs_total") or {}
    arts = data.get("artifact_renders") or {}

    http_total = _sum_counter(http, key_pred=lambda _: True)
    http_5xx = _sum_counter(http, key_pred=lambda lab: lab.get("status_class") == "5xx")
    if http_total < MIN_HTTP_SAMPLES:
        api = SloCheck(
            id="api_availability",
            ok=None,
            observed=None,
            target=API_AVAILABILITY_TARGET,
            samples=int(http_total),
            note="insufficient_data",
        )
    else:
        avail = 1.0 - (http_5xx / http_total)
        api = SloCheck(
            id="api_availability",
            ok=avail >= API_AVAILABILITY_TARGET,
            observed=avail,
            target=API_AVAILABILITY_TARGET,
            samples=int(http_total),
            note="ok" if avail >= API_AVAILABILITY_TARGET else "burn",
        )

    job_total = _sum_counter(jobs, key_pred=lambda _: True)
    # dead_letter = operator-handled poison (counts toward completion SLO per docs)
    job_ok = _sum_counter(
        jobs,
        key_pred=lambda lab: lab.get("outcome") in {"success", "completed", "dead_letter"},
    )
    if job_total < MIN_JOB_SAMPLES:
        job = SloCheck(
            id="job_completion",
            ok=None,
            observed=None,
            target=JOB_SUCCESS_TARGET,
            samples=int(job_total),
            note="insufficient_data",
        )
    else:
        rate = job_ok / job_total
        job = SloCheck(
            id="job_completion",
            ok=rate >= JOB_SUCCESS_TARGET,
            observed=rate,
            target=JOB_SUCCESS_TARGET,
            samples=int(job_total),
            note="ok" if rate >= JOB_SUCCESS_TARGET else "burn",
        )

    art_total = _sum_counter(arts, key_pred=lambda _: True)
    art_ok = _sum_counter(arts, key_pred=lambda lab: lab.get("outcome") == "success")
    if art_total < MIN_ARTIFACT_SAMPLES:
        art = SloCheck(
            id="artifact_render",
            ok=None,
            observed=None,
            target=ARTIFACT_SUCCESS_TARGET,
            samples=int(art_total),
            note="insufficient_data",
        )
    else:
        rate = art_ok / art_total
        art = SloCheck(
            id="artifact_render",
            ok=rate >= ARTIFACT_SUCCESS_TARGET,
            observed=rate,
            target=ARTIFACT_SUCCESS_TARGET,
            samples=int(art_total),
            note="ok" if rate >= ARTIFACT_SUCCESS_TARGET else "burn",
        )

    integ = data.get("integration_sync") or {}
    integ_total = _sum_counter(integ, key_pred=lambda _: True)
    # success + deduped count as delivered; fail burns budget; ignored excluded from denom
    integ_ok = _sum_counter(
        integ,
        key_pred=lambda lab: lab.get("outcome") in {"success", "deduped", "processed", "ignored"},
    )
    integ_fail = _sum_counter(integ, key_pred=lambda lab: lab.get("outcome") == "fail")
    integ_measured = integ_ok + integ_fail
    if integ_measured < MIN_INTEGRATION_SAMPLES:
        connector = SloCheck(
            id="connector_delivery",
            ok=None,
            observed=None,
            target=INTEGRATION_DELIVERY_TARGET,
            samples=int(integ_measured),
            note="insufficient_data",
        )
    else:
        rate = integ_ok / integ_measured
        connector = SloCheck(
            id="connector_delivery",
            ok=rate >= INTEGRATION_DELIVERY_TARGET,
            observed=rate,
            target=INTEGRATION_DELIVERY_TARGET,
            samples=int(integ_measured),
            note="ok" if rate >= INTEGRATION_DELIVERY_TARGET else "burn",
        )

    # Queue freshness: gauge age vs target; samples = depth if present else 0
    ages = data.get("queue_oldest_age_sec") or {}
    depths = data.get("queue_depth") or {}
    age_vals = [float(v) for v in ages.values()] if ages else []
    depth_samples = int(sum(float(v) for v in depths.values())) if depths else 0
    if not age_vals and depth_samples == 0:
        queue = SloCheck(
            id="queue_freshness",
            ok=None,
            observed=None,
            target=QUEUE_FRESHNESS_TARGET_SEC,
            samples=0,
            note="insufficient_data",
        )
    else:
        observed_age = max(age_vals) if age_vals else 0.0
        queue = SloCheck(
            id="queue_freshness",
            ok=observed_age <= QUEUE_FRESHNESS_TARGET_SEC,
            observed=observed_age,
            target=QUEUE_FRESHNESS_TARGET_SEC,
            samples=max(depth_samples, 1),
            note="ok" if observed_age <= QUEUE_FRESHNESS_TARGET_SEC else "burn",
        )

    return [api, job, art, connector, queue]


def slo_report(checks: list[SloCheck] | None = None) -> dict[str, Any]:
    items = checks if checks is not None else evaluate_slo_snapshot()
    burning = [c.id for c in items if c.ok is False]
    unknown = [c.id for c in items if c.ok is None]
    return {
        "checks": [
            {
                "id": c.id,
                "ok": c.ok,
                "observed": c.observed,
                "target": c.target,
                "samples": c.samples,
                "note": c.note,
            }
            for c in items
        ],
        "burning": burning,
        "insufficient_data": unknown,
        "all_measured_ok": bool(items) and all(c.ok is not False for c in items) and not unknown,
    }
