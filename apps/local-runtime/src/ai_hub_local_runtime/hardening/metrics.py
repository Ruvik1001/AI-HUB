"""In-process metrics for Local Inference Runtime (Stage 10)."""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any


@dataclass
class LatencySample:
    at: float
    ms: float
    ok: bool


class MetricsRegistry:
    """Process-local counters — no prompt bodies, no secrets."""

    def __init__(self, *, max_latency_samples: int = 256) -> None:
        self._lock = threading.Lock()
        self.counters: dict[str, int] = {}
        self.gauges: dict[str, float] = {}
        self._latencies: deque[LatencySample] = deque(maxlen=max_latency_samples)
        self._last_errors: deque[str] = deque(maxlen=32)
        self.started_at = time.time()

    def incr(self, name: str, n: int = 1) -> None:
        with self._lock:
            self.counters[name] = self.counters.get(name, 0) + n

    def set_gauge(self, name: str, value: float) -> None:
        with self._lock:
            self.gauges[name] = float(value)

    def observe_latency(self, name: str, ms: float, *, ok: bool) -> None:
        with self._lock:
            self.counters[f"{name}_count"] = self.counters.get(f"{name}_count", 0) + 1
            if ok:
                self.counters[f"{name}_success"] = self.counters.get(f"{name}_success", 0) + 1
            else:
                self.counters[f"{name}_error"] = self.counters.get(f"{name}_error", 0) + 1
            self._latencies.append(LatencySample(at=time.time(), ms=ms, ok=ok))
            # Rolling sum for avg
            key = f"{name}_latency_ms_sum"
            self.counters[key] = self.counters.get(key, 0) + int(ms)

    def record_error(self, code: str) -> None:
        with self._lock:
            self._last_errors.append(str(code)[:120])
            self.counters["errors_total"] = self.counters.get("errors_total", 0) + 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            inf_n = self.counters.get("inference_count", 0)
            inf_ok = self.counters.get("inference_success", 0)
            load_n = self.counters.get("model_load_count", 0)
            return {
                "uptime_sec": round(time.time() - self.started_at, 3),
                "counters": dict(self.counters),
                "gauges": dict(self.gauges),
                "derived": {
                    "local_success_rate": (inf_ok / inf_n) if inf_n else None,
                    "avg_inference_latency_ms": (
                        self.counters.get("inference_latency_ms_sum", 0) / inf_n if inf_n else None
                    ),
                    "avg_model_load_ms": (
                        self.counters.get("model_load_latency_ms_sum", 0) / load_n if load_n else None
                    ),
                },
                "recent_errors": list(self._last_errors),
                "latency_samples": len(self._latencies),
            }


_METRICS: MetricsRegistry | None = None


def get_metrics() -> MetricsRegistry:
    global _METRICS
    if _METRICS is None:
        _METRICS = MetricsRegistry()
    return _METRICS


def reset_metrics_for_tests() -> MetricsRegistry:
    global _METRICS
    _METRICS = MetricsRegistry()
    return _METRICS
