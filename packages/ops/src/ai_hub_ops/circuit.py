"""Circuit breaker, cooldown, emergency kill switch for remediation."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any


@dataclass
class CircuitState:
    failures: int = 0
    opened_at: float | None = None
    last_success_at: float | None = None
    last_attempt_at: float | None = None


_CIRCUITS: dict[str, CircuitState] = {}
_KILL = {"enabled": False, "reason": "", "at": None}


def kill_switch_engaged() -> bool:
    env = os.getenv("AIHUB_OPS_KILL_SWITCH", "").lower() in {"1", "true", "yes"}
    return env or bool(_KILL["enabled"])


def set_kill_switch(*, enabled: bool, reason: str = "") -> dict[str, Any]:
    _KILL["enabled"] = enabled
    _KILL["reason"] = reason
    _KILL["at"] = time.time()
    return dict(_KILL)


def kill_switch_status() -> dict[str, Any]:
    return {
        "enabled": kill_switch_engaged(),
        "reason": _KILL.get("reason") or ("env" if os.getenv("AIHUB_OPS_KILL_SWITCH") else ""),
        "at": _KILL.get("at"),
    }


def circuit_key(service: str, environment: str, runbook_id: str) -> str:
    return f"{service}:{environment}:{runbook_id}"


def can_execute(
    key: str,
    *,
    cooldown_sec: float,
    max_failures: int = 3,
    open_sec: float = 600.0,
    now: float | None = None,
) -> tuple[bool, str]:
    if kill_switch_engaged():
        return False, "kill_switch"
    t = now if now is not None else time.time()
    st = _CIRCUITS.setdefault(key, CircuitState())
    if st.opened_at and t - st.opened_at < open_sec:
        return False, "circuit_open"
    if st.opened_at and t - st.opened_at >= open_sec:
        st.opened_at = None
        st.failures = 0
    if st.last_attempt_at and t - st.last_attempt_at < cooldown_sec:
        return False, "cooldown"
    if st.failures >= max_failures:
        st.opened_at = t
        return False, "circuit_open"
    return True, "ok"


def record_attempt(key: str, *, ok: bool, now: float | None = None) -> None:
    t = now if now is not None else time.time()
    st = _CIRCUITS.setdefault(key, CircuitState())
    st.last_attempt_at = t
    if ok:
        st.failures = 0
        st.last_success_at = t
        st.opened_at = None
    else:
        st.failures += 1
        if st.failures >= 3:
            st.opened_at = t


def reset_circuits() -> None:
    _CIRCUITS.clear()
