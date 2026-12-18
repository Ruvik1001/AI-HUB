"""In-process metrics with cardinality controls (Prometheus-friendly export).

Never use tenant_id / user_id / job_id as metric labels.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

# Labels allowed on counters/histograms — closed set
ALLOWED_LABEL_KEYS = frozenset(
    {
        "service",
        "route_class",
        "method",
        "status_class",  # 2xx|4xx|5xx
        "handler",
        "provider",
        "tool_class",  # mcp|native|artifact|integration — not raw tool name if unbounded
        "outcome",  # success|retry|fail|cancel
        "error_class",  # retryable|terminal|timeout|rate_limit
    }
)

FORBIDDEN_LABEL_KEYS = frozenset(
    {"tenant_id", "hub_id", "user_id", "job_id", "project_id", "trace_id", "email", "actor_id"}
)


def _label_key(labels: dict[str, str]) -> tuple[tuple[str, str], ...]:
    clean: dict[str, str] = {}
    for k, v in labels.items():
        if k in FORBIDDEN_LABEL_KEYS:
            continue
        if k not in ALLOWED_LABEL_KEYS:
            continue
        clean[k] = str(v)[:64]
    return tuple(sorted(clean.items()))


@dataclass
class _Counter:
    values: dict[tuple[tuple[str, str], ...], float] = field(default_factory=lambda: defaultdict(float))

    def inc(self, labels: dict[str, str], amount: float = 1.0) -> None:
        self.values[_label_key(labels)] += amount


@dataclass
class _Histogram:
    """Simple sum/count/max for latency — enough for SLO baselines."""

    count: dict[tuple[tuple[str, str], ...], int] = field(default_factory=lambda: defaultdict(int))
    total: dict[tuple[tuple[str, str], ...], float] = field(default_factory=lambda: defaultdict(float))
    maximum: dict[tuple[tuple[str, str], ...], float] = field(default_factory=lambda: defaultdict(float))

    def observe(self, labels: dict[str, str], value: float) -> None:
        key = _label_key(labels)
        self.count[key] += 1
        self.total[key] += value
        if value > self.maximum[key]:
            self.maximum[key] = value


@dataclass
class _Gauge:
    values: dict[tuple[tuple[str, str], ...], float] = field(default_factory=dict)

    def set(self, labels: dict[str, str], value: float) -> None:
        self.values[_label_key(labels)] = value


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.http_requests = _Counter()
        self.http_latency_ms = _Histogram()
        self.jobs_total = _Counter()
        self.jobs_latency_ms = _Histogram()
        self.job_retries = _Counter()
        self.tool_calls = _Counter()
        self.tool_timeouts = _Counter()
        self.mcp_health = _Gauge()
        self.provider_rate_limits = _Counter()
        self.artifact_renders = _Counter()
        self.artifact_latency_ms = _Histogram()
        self.cost_usd = _Counter()  # labeled by provider only
        self.tokens = _Counter()  # labeled by provider + direction in outcome? use provider
        self.queue_oldest_age_sec = _Gauge()
        self.queue_depth = _Gauge()
        self.worker_leases = _Gauge()
        self.db_pool = _Gauge()
        self.integration_sync = _Counter()
        self.inference_total = _Counter()  # local vs cloud routing outcomes
        self.inference_fallback = _Counter()
        self.device_connection = _Gauge()  # device gateway online/offline
        self.started_at = time.time()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "http_requests": dict(self.http_requests.values),
                "http_latency_ms_avg": {
                    k: (self.http_latency_ms.total[k] / self.http_latency_ms.count[k])
                    for k in self.http_latency_ms.count
                },
                "jobs_total": dict(self.jobs_total.values),
                "jobs_latency_ms_avg": {
                    k: (self.jobs_latency_ms.total[k] / self.jobs_latency_ms.count[k])
                    for k in self.jobs_latency_ms.count
                },
                "job_retries": dict(self.job_retries.values),
                "tool_calls": dict(self.tool_calls.values),
                "tool_timeouts": dict(self.tool_timeouts.values),
                "provider_rate_limits": dict(self.provider_rate_limits.values),
                "artifact_renders": dict(self.artifact_renders.values),
                "artifact_latency_ms_avg": {
                    k: (self.artifact_latency_ms.total[k] / self.artifact_latency_ms.count[k])
                    for k in self.artifact_latency_ms.count
                },
                "cost_usd": dict(self.cost_usd.values),
                "tokens": dict(self.tokens.values),
                "queue_oldest_age_sec": dict(self.queue_oldest_age_sec.values),
                "queue_depth": dict(self.queue_depth.values),
                "worker_leases": dict(self.worker_leases.values),
                "db_pool": dict(self.db_pool.values),
                "mcp_health": dict(self.mcp_health.values),
                "integration_sync": dict(self.integration_sync.values),
                "inference_total": dict(self.inference_total.values),
                "inference_fallback": dict(self.inference_fallback.values),
                "device_connection": dict(self.device_connection.values),
                "uptime_sec": time.time() - self.started_at,
            }

    def prometheus_text(self) -> str:
        """Export a minimal Prometheus text exposition (low cardinality)."""
        lines: list[str] = []
        snap = self.snapshot()

        def _fmt_labels(key: tuple) -> str:
            if not key:
                return ""
            parts = [f'{k}="{v}"' for k, v in key]
            return "{" + ",".join(parts) + "}"

        for key, val in snap["http_requests"].items():
            lines.append(f"aihub_http_requests_total{_fmt_labels(key)} {val}")
        for key, val in snap["http_latency_ms_avg"].items():
            lines.append(f"aihub_http_latency_ms_avg{_fmt_labels(key)} {val}")
        for key, val in snap["jobs_total"].items():
            lines.append(f"aihub_jobs_total{_fmt_labels(key)} {val}")
        for key, val in snap["jobs_latency_ms_avg"].items():
            lines.append(f"aihub_jobs_latency_ms_avg{_fmt_labels(key)} {val}")
        for key, val in snap["job_retries"].items():
            lines.append(f"aihub_job_retries_total{_fmt_labels(key)} {val}")
        for key, val in snap["tool_calls"].items():
            lines.append(f"aihub_tool_calls_total{_fmt_labels(key)} {val}")
        for key, val in snap["tool_timeouts"].items():
            lines.append(f"aihub_tool_timeouts_total{_fmt_labels(key)} {val}")
        for key, val in snap["provider_rate_limits"].items():
            lines.append(f"aihub_provider_rate_limits_total{_fmt_labels(key)} {val}")
        for key, val in snap["artifact_renders"].items():
            lines.append(f"aihub_artifact_renders_total{_fmt_labels(key)} {val}")
        for key, val in snap["artifact_latency_ms_avg"].items():
            lines.append(f"aihub_artifact_latency_ms_avg{_fmt_labels(key)} {val}")
        for key, val in snap["cost_usd"].items():
            lines.append(f"aihub_cost_usd_total{_fmt_labels(key)} {val}")
        for key, val in snap["tokens"].items():
            lines.append(f"aihub_tokens_total{_fmt_labels(key)} {val}")
        for key, val in snap["queue_oldest_age_sec"].items():
            lines.append(f"aihub_queue_oldest_age_seconds{_fmt_labels(key)} {val}")
        for key, val in snap["queue_depth"].items():
            lines.append(f"aihub_queue_depth{_fmt_labels(key)} {val}")
        for key, val in snap["worker_leases"].items():
            lines.append(f"aihub_worker_leases{_fmt_labels(key)} {val}")
        for key, val in snap["db_pool"].items():
            lines.append(f"aihub_db_pool{_fmt_labels(key)} {val}")
        for key, val in snap["mcp_health"].items():
            lines.append(f"aihub_mcp_health{_fmt_labels(key)} {val}")
        for key, val in snap["integration_sync"].items():
            lines.append(f"aihub_integration_sync_total{_fmt_labels(key)} {val}")
        for key, val in snap["inference_total"].items():
            lines.append(f"aihub_inference_total{_fmt_labels(key)} {val}")
        for key, val in snap["inference_fallback"].items():
            lines.append(f"aihub_inference_fallback_total{_fmt_labels(key)} {val}")
        for key, val in snap["device_connection"].items():
            lines.append(f"aihub_device_connection{_fmt_labels(key)} {val}")
        lines.append(f"aihub_process_uptime_seconds {snap['uptime_sec']}")
        return "\n".join(lines) + "\n"


METRICS = MetricsRegistry()


def record_http(*, method: str, route_class: str, status_code: int, latency_ms: float, service: str = "api") -> None:
    status_class = f"{status_code // 100}xx"
    labels = {
        "service": service,
        "method": method.upper(),
        "route_class": route_class,
        "status_class": status_class,
    }
    with METRICS._lock:
        METRICS.http_requests.inc(labels)
        METRICS.http_latency_ms.observe(labels, latency_ms)


def record_job(
    *,
    handler: str,
    outcome: str,
    latency_ms: float | None = None,
    retries: int = 0,
    service: str = "worker",
) -> None:
    labels = {"service": service, "handler": handler[:64], "outcome": outcome}
    with METRICS._lock:
        METRICS.jobs_total.inc(labels)
        if retries:
            METRICS.job_retries.inc({"service": service, "handler": handler[:64]}, float(retries))
        if latency_ms is not None:
            METRICS.jobs_latency_ms.observe(labels, latency_ms)


def record_tool(*, tool_class: str, outcome: str, timeout: bool = False, provider: str | None = None) -> None:
    labels = {"tool_class": tool_class, "outcome": outcome}
    if provider:
        labels["provider"] = provider[:64]
    with METRICS._lock:
        METRICS.tool_calls.inc(labels)
        if timeout:
            METRICS.tool_timeouts.inc({"tool_class": tool_class})


def record_provider_rate_limit(*, provider: str) -> None:
    with METRICS._lock:
        METRICS.provider_rate_limits.inc({"provider": provider[:64]})


def record_artifact(*, outcome: str, latency_ms: float | None = None) -> None:
    labels = {"outcome": outcome, "service": "artifact"}
    with METRICS._lock:
        METRICS.artifact_renders.inc(labels)
        if latency_ms is not None:
            METRICS.artifact_latency_ms.observe(labels, latency_ms)


def set_queue_gauges(*, oldest_age_sec: float, depth: int, service: str = "worker") -> None:
    with METRICS._lock:
        METRICS.queue_oldest_age_sec.set({"service": service}, float(oldest_age_sec))
        METRICS.queue_depth.set({"service": service}, float(depth))


def set_worker_leases(*, active: int, service: str = "worker") -> None:
    with METRICS._lock:
        METRICS.worker_leases.set({"service": service}, float(active))


def set_db_pool(*, checked_out: int, size: int, service: str = "api") -> None:
    """Pool gauges — outcome encodes size vs checked_out (no high-card labels)."""
    with METRICS._lock:
        METRICS.db_pool.set({"service": service, "outcome": "checked_out"}, float(checked_out))
        METRICS.db_pool.set({"service": service, "outcome": "size"}, float(size))


def set_mcp_health(*, healthy: bool, service: str = "mcp") -> None:
    """1 = healthy/ready, 0 = unhealthy. Never label by server_id."""
    with METRICS._lock:
        METRICS.mcp_health.set({"service": service}, 1.0 if healthy else 0.0)


def record_integration_sync(*, outcome: str, provider: str | None = None) -> None:
    """Webhook/sync outcomes: success|deduped|fail|ignored — provider allowlisted class only."""
    labels = {"outcome": outcome, "tool_class": "integration"}
    if provider:
        labels["provider"] = provider[:64]
    with METRICS._lock:
        METRICS.integration_sync.inc(labels)


def record_inference(
    *,
    executor: str,
    outcome: str,
    fallback_used: bool = False,
    provider: str | None = None,
) -> None:
    """Local/cloud inference counters — executor is device|colocated_local|cloud|mock."""
    route = "local" if executor in {"device", "colocated_local"} else "cloud"
    if executor == "mock":
        route = "mock"
    labels = {"service": "llm", "outcome": outcome, "route_class": route}
    if provider:
        labels["provider"] = provider[:64]
    with METRICS._lock:
        METRICS.inference_total.inc(labels)
        if fallback_used:
            METRICS.inference_fallback.inc({"service": "llm", "outcome": outcome, "route_class": route})


def set_device_connection(*, online: bool, service: str = "device_gateway") -> None:
    with METRICS._lock:
        METRICS.device_connection.set({"service": service}, 1.0 if online else 0.0)
