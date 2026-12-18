"""Separate MCP timeout budgets: connect / initialize / list / invoke / read / overall."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TimeoutBudget:
    connect_seconds: float = 10.0
    initialize_seconds: float = 15.0
    list_tools_seconds: float = 20.0
    invoke_seconds: float = 60.0
    read_seconds: float = 60.0
    overall_seconds: float = 120.0

    def client_read_timeout(self) -> float:
        """SDK Client read_timeout_seconds — min of invoke/read/overall."""
        return min(self.invoke_seconds, self.read_seconds, self.overall_seconds)

    def httpx_connect(self) -> float:
        return self.connect_seconds

    def httpx_read(self) -> float:
        return max(self.read_seconds, self.invoke_seconds)


def timeouts_from_config(config: dict[str, Any] | None) -> TimeoutBudget:
    cfg = config or {}
    raw = cfg.get("timeouts") if isinstance(cfg.get("timeouts"), dict) else {}
    # Legacy single `timeout` maps to invoke + read
    legacy = float(cfg.get("timeout") or 0) or None
    invoke = float(raw.get("invoke") or legacy or 60.0)
    read = float(raw.get("read") or legacy or invoke)
    return TimeoutBudget(
        connect_seconds=float(raw.get("connect") or 10.0),
        initialize_seconds=float(raw.get("initialize") or 15.0),
        list_tools_seconds=float(raw.get("list_tools") or raw.get("list") or 20.0),
        invoke_seconds=invoke,
        read_seconds=read,
        overall_seconds=float(raw.get("overall") or max(120.0, invoke + 30.0)),
    )
