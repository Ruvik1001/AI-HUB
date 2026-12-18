"""Automatic fallback chain with bounded retries and selection traces."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class FallbackReason(str, Enum):
    MEMORY = "memory_pressure"
    MISSING_CAPABILITY = "missing_capability"
    RUNTIME_STOPPED = "runtime_stopped"
    MODEL_HANG = "model_hang"
    TIMEOUT = "timeout"
    INVALID_JSON_SCHEMA = "invalid_json_schema"
    QUALITY_FAILED = "quality_check_failed"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    LOCAL_NODE_UNAVAILABLE = "local_node_unavailable"
    ATTEMPTS_EXHAUSTED = "attempts_exhausted"
    PRIVACY_BLOCKED = "privacy_blocked"
    SUCCESS = "success"
    OTHER = "other"


@dataclass
class FallbackHop:
    attempt: int
    provider: str
    model: str
    executor: str
    reason: str
    error_class: str = ""
    ok: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FallbackTrace:
    hops: list[FallbackHop] = field(default_factory=list)
    exhausted: bool = False
    final_reason: str = ""
    cycle_blocked: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "hops": [h.to_dict() for h in self.hops],
            "exhausted": self.exhausted,
            "final_reason": self.final_reason,
            "cycle_blocked": self.cycle_blocked,
        }


class FallbackOrchestrator:
    """
    Walk a provider/model chain with hard caps.
    Prevents infinite retries and cyclic provider switching.
    """

    def __init__(
        self,
        chain: list[tuple[str, str, str]],
        *,
        max_attempts: int = 4,
        max_per_provider: int = 2,
    ) -> None:
        # chain items: (provider, model, executor)
        self._chain = list(chain)
        self.max_attempts = max(1, int(max_attempts))
        self.max_per_provider = max(1, int(max_per_provider))
        self.trace = FallbackTrace()
        self._seen: set[tuple[str, str]] = set()
        self._provider_fails: dict[str, int] = {}
        self._index = 0
        self._attempts = 0

    @property
    def remaining(self) -> int:
        return max(0, self.max_attempts - self._attempts)

    def next_candidate(self) -> tuple[str, str, str] | None:
        while self._index < len(self._chain):
            if self._attempts >= self.max_attempts:
                self.trace.exhausted = True
                self.trace.final_reason = FallbackReason.ATTEMPTS_EXHAUSTED.value
                return None
            provider, model, executor = self._chain[self._index]
            self._index += 1
            key = (provider, model)
            if key in self._seen:
                self.trace.cycle_blocked = True
                continue
            if self._provider_fails.get(provider, 0) >= self.max_per_provider:
                continue
            self._seen.add(key)
            return provider, model, executor
        self.trace.exhausted = True
        if not self.trace.final_reason:
            self.trace.final_reason = FallbackReason.ATTEMPTS_EXHAUSTED.value
        return None

    def record(
        self,
        *,
        provider: str,
        model: str,
        executor: str,
        reason: FallbackReason | str,
        error_class: str = "",
        ok: bool = False,
    ) -> None:
        self._attempts += 1
        r = reason.value if isinstance(reason, FallbackReason) else str(reason)
        self.trace.hops.append(
            FallbackHop(
                attempt=self._attempts,
                provider=provider,
                model=model,
                executor=executor,
                reason=r,
                error_class=error_class,
                ok=ok,
            )
        )
        if ok:
            self.trace.final_reason = FallbackReason.SUCCESS.value
            self.trace.exhausted = False
        else:
            self._provider_fails[provider] = self._provider_fails.get(provider, 0) + 1
            self.trace.final_reason = r

    def is_exhausted(self) -> bool:
        return self.trace.exhausted or self._attempts >= self.max_attempts or self._index >= len(
            self._chain
        )


def map_error_to_fallback_reason(error_class: str, detail: str = "") -> FallbackReason:
    ec = (error_class or "").lower()
    d = (detail or "").lower()
    if ec == "timeout" or "timeout" in d or "hang" in d:
        return FallbackReason.TIMEOUT if "hang" not in d else FallbackReason.MODEL_HANG
    if "oom" in d or "memory" in d or "vram" in d:
        return FallbackReason.MEMORY
    if "json" in d or "schema" in d or ec == "invalid_json_schema":
        return FallbackReason.INVALID_JSON_SCHEMA
    if "quality" in d:
        return FallbackReason.QUALITY_FAILED
    if "capability" in d or ec == "missing_capability":
        return FallbackReason.MISSING_CAPABILITY
    if "runtime" in d or "stopped" in d:
        return FallbackReason.RUNTIME_STOPPED
    if "local" in d and ("unavailable" in d or "offline" in d):
        return FallbackReason.LOCAL_NODE_UNAVAILABLE
    if ec in {"unavailable_model", "provider_error", "auth"}:
        return FallbackReason.PROVIDER_UNAVAILABLE
    if "privacy" in d:
        return FallbackReason.PRIVACY_BLOCKED
    return FallbackReason.OTHER
