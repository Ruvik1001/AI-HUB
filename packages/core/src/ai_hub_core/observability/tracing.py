"""Lightweight span recorder (OTel-compatible shape; optional SDK bridge)."""

from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator

from ai_hub_core.observability.context import TraceContext, attach_context, current_context
from ai_hub_core.observability.sanitize import sanitize_attributes

_SPANS: list[dict[str, Any]] = []
_MAX_SPANS = 500


@dataclass
class Span:
    name: str
    ctx: TraceContext
    started_at: float = field(default_factory=time.time)
    ended_at: float | None = None
    status: str = "ok"
    attributes: dict[str, Any] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)

    def set_attribute(self, key: str, value: Any) -> None:
        self.attributes.update(sanitize_attributes({key: value}))

    def add_event(self, name: str, attrs: dict[str, Any] | None = None) -> None:
        self.events.append({"name": name, "at": time.time(), "attrs": sanitize_attributes(attrs)})

    def end(self, *, status: str = "ok") -> dict[str, Any]:
        self.ended_at = time.time()
        self.status = status
        record = {
            "name": self.name,
            "trace_id": self.ctx.trace_id,
            "span_id": self.ctx.span_id,
            "parent_span_id": self.ctx.parent_span_id,
            "duration_ms": round((self.ended_at - self.started_at) * 1000, 2),
            "status": self.status,
            "attributes": sanitize_attributes(
                {
                    **self.ctx.to_public_dict(),
                    **self.attributes,
                }
            ),
            "events": self.events,
        }
        _SPANS.append(record)
        if len(_SPANS) > _MAX_SPANS:
            del _SPANS[: len(_SPANS) - _MAX_SPANS]
        # Optional OpenTelemetry bridge
        try:
            from opentelemetry import trace  # type: ignore

            tracer = trace.get_tracer("ai-hub")
            with tracer.start_as_current_span(self.name) as otel_span:
                for k, v in record["attributes"].items():
                    if isinstance(v, (str, int, float, bool)):
                        otel_span.set_attribute(k, v)
        except Exception:  # noqa: BLE001 — optional
            pass
        return record


def start_span(name: str, *, ctx: TraceContext | None = None, **attrs: Any) -> Span:
    parent = ctx or current_context() or TraceContext()
    child = parent.child(name=name)
    span = Span(name=name, ctx=child, attributes=sanitize_attributes(attrs))
    return span


def end_span(span: Span, *, status: str = "ok") -> dict[str, Any]:
    return span.end(status=status)


@contextmanager
def span_scope(name: str, **attrs: Any) -> Iterator[Span]:
    span = start_span(name, **attrs)
    token = attach_context(span.ctx)
    try:
        yield span
        end_span(span, status="ok")
    except Exception:
        end_span(span, status="error")
        raise
    finally:
        from ai_hub_core.observability.context import reset_context

        reset_context(token)


def recent_spans(*, trace_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    items = list(_SPANS)
    if trace_id:
        items = [s for s in items if s.get("trace_id") == trace_id]
    return items[-limit:]


def clear_spans_for_tests() -> None:
    _SPANS.clear()
