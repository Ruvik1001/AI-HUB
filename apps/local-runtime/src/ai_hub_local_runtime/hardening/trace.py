"""Request tracing — correlation from HTTP entry to engine call."""

from __future__ import annotations

import time
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

_correlation: ContextVar[str | None] = ContextVar("aihub_correlation_id", default=None)
_task_id: ContextVar[str | None] = ContextVar("aihub_task_id", default=None)


def new_correlation_id() -> str:
    return uuid.uuid4().hex[:16]


def get_correlation_id() -> str | None:
    return _correlation.get()


def get_task_id() -> str | None:
    return _task_id.get()


def set_request_ids(*, correlation_id: str | None = None, task_id: str | None = None) -> None:
    if correlation_id is not None:
        _correlation.set(correlation_id)
    if task_id is not None:
        _task_id.set(task_id)


@dataclass
class Span:
    name: str
    started_at: float = field(default_factory=time.perf_counter)
    ended_at: float | None = None
    attrs: dict[str, Any] = field(default_factory=dict)
    children: list[Span] = field(default_factory=list)

    def end(self, **attrs: Any) -> None:
        self.attrs.update(attrs)
        self.ended_at = time.perf_counter()

    @property
    def duration_ms(self) -> float:
        end = self.ended_at if self.ended_at is not None else time.perf_counter()
        return (end - self.started_at) * 1000.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "duration_ms": round(self.duration_ms, 3),
            "attrs": dict(self.attrs),
            "children": [c.to_dict() for c in self.children],
        }


class Trace:
    def __init__(self, name: str = "request") -> None:
        self.root = Span(name=name)
        self.correlation_id = get_correlation_id() or new_correlation_id()
        set_request_ids(correlation_id=self.correlation_id)

    def span(self, name: str, **attrs: Any) -> Span:
        child = Span(name=name, attrs=dict(attrs))
        self.root.children.append(child)
        return child

    def finish(self, **attrs: Any) -> dict[str, Any]:
        self.root.end(**attrs)
        return {
            "correlation_id": self.correlation_id,
            "task_id": get_task_id(),
            "trace": self.root.to_dict(),
        }
