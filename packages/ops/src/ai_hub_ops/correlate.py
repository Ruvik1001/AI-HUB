"""Deduplicate deliveries and correlate events into incident keys."""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from typing import Any

from ai_hub_ops.schema import TelemetryEvent


@dataclass
class CorrelationBucket:
    correlation_key: str
    service: str
    environment: str
    events: list[TelemetryEvent] = field(default_factory=list)
    first_at: float = 0.0
    last_at: float = 0.0


_BUCKETS: dict[str, CorrelationBucket] = {}


def correlation_key_for(event: TelemetryEvent) -> str:
    """Same service+env+fingerprint (or deploy/release affinity) → one incident."""
    base = event.fingerprint or event.event_type
    # Deploy failures correlate with nearby error spikes via release when present
    release = event.release or ""
    raw = f"{event.service}|{event.environment}|{base}|{release[:12]}"
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def ingest_correlated(event: TelemetryEvent, *, window_sec: float = 900.0) -> CorrelationBucket:
    key = correlation_key_for(event)
    now = event.occurred_at or time.time()
    bucket = _BUCKETS.get(key)
    if bucket and now - bucket.last_at > window_sec:
        # Stale bucket — start fresh but keep key
        bucket = CorrelationBucket(
            correlation_key=key,
            service=event.service,
            environment=event.environment,
            first_at=now,
            last_at=now,
        )
        _BUCKETS[key] = bucket
    if not bucket:
        bucket = CorrelationBucket(
            correlation_key=key,
            service=event.service,
            environment=event.environment,
            first_at=now,
            last_at=now,
        )
        _BUCKETS[key] = bucket
    # Dedup same delivery_id inside bucket
    if any(e.delivery_id == event.delivery_id for e in bucket.events):
        return bucket
    bucket.events.append(event)
    bucket.last_at = now
    return bucket


def merge_related(
    primary: CorrelationBucket,
    others: list[TelemetryEvent],
    *,
    max_events: int = 50,
) -> CorrelationBucket:
    """Attach related context events (traces, deploy) without inventing causality."""
    for ev in others:
        if any(e.delivery_id == ev.delivery_id for e in primary.events):
            continue
        if ev.service != primary.service or ev.environment != primary.environment:
            continue
        primary.events.append(ev)
        if len(primary.events) > max_events:
            primary.events = primary.events[-max_events:]
    return primary


def reset_correlation() -> None:
    _BUCKETS.clear()


def timeline_from_events(events: list[TelemetryEvent]) -> list[dict[str, Any]]:
    rows = []
    for ev in sorted(events, key=lambda e: e.occurred_at or 0):
        rows.append(
            {
                "at": ev.occurred_at,
                "source": ev.source.value,
                "event_type": ev.event_type,
                "title": ev.title,
                "delivery_id": ev.delivery_id,
                "trace_id": ev.trace_id,
                "release": ev.release,
            }
        )
    return rows
