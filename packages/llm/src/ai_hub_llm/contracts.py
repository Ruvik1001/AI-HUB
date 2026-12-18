"""Unified LLM contracts — normalized request/response and inspectable routing."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class ModelCapabilities:
    tools: bool = False
    streaming: bool = False
    vision: bool = False
    structured_output: bool = False
    reasoning: bool = False
    privacy_local: bool = False
    context_window: int = 0
    max_output_tokens: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def supports(self, required: list[str] | None) -> tuple[bool, list[str]]:
        """Return (ok, missing). Unknown capability names are treated as missing (fail-closed)."""
        missing: list[str] = []
        caps = {
            "tools": self.tools,
            "streaming": self.streaming,
            "vision": self.vision,
            "structured_output": self.structured_output,
            "reasoning": self.reasoning,
            "privacy_local": self.privacy_local,
        }
        for r in required or []:
            key = str(r).lower().strip()
            if not key:
                continue
            if key not in caps:
                missing.append(key)
            elif not caps[key]:
                missing.append(key)
        return (not missing, missing)


@dataclass
class RoutingDecision:
    selected_provider: str
    selected_model: str
    tier: str
    reason: str
    required_capabilities: list[str] = field(default_factory=list)
    estimated_cost_usd: float = 0.0
    budget_remaining_usd: float | None = None
    fallback_chain: list[str] = field(default_factory=list)
    privacy_policy: str = "cloud"  # cloud | local | mixed
    data_residency_note: str | None = None
    rejected_candidates: list[dict[str, str]] = field(default_factory=list)
    # Execution location — agents must not infer this from model display names.
    # cloud | colocated_local | device | mock | "" (unresolved)
    executor: str = "cloud"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NormalizedUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float | None = None
    provider_usage_raw: bool = False  # True if provider returned usage fields
    usage_missing: bool = False

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        if self.usage_missing:
            d["note"] = "provider_usage_missing_estimated"
        return d


@dataclass
class NormalizedChatResponse:
    content: str
    model: str
    provider: str
    usage: NormalizedUsage
    finish_reason: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    refusal: str | None = None
    mocked: bool = False
    routing: RoutingDecision | None = None
    error_class: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "content": self.content,
            "model": self.model,
            "provider": self.provider,
            "usage": self.usage.to_dict(),
            "finish_reason": self.finish_reason,
            "tool_calls": self.tool_calls,
            "refusal": self.refusal,
            "mocked": self.mocked,
            "routing": self.routing.to_dict() if self.routing else None,
            "error_class": self.error_class,
        }


# Transient errors safe to retry once with backoff
TRANSIENT_ERROR_MARKERS = (
    "429",
    "rate_limit",
    "timeout",
    "timed out",
    "503",
    "502",
    "504",
    "connection reset",
    "temporarily unavailable",
    "overloaded",
)


def classify_provider_error(exc: BaseException | str) -> str:
    msg = str(exc).lower()
    if any(m in msg for m in ("401", "403", "unauthorized", "invalid api key", "authentication")):
        return "auth"
    if any(m in msg for m in ("404", "model_not_found", "does not exist", "unknown model")):
        return "unavailable_model"
    if any(m in msg for m in ("context", "maximum context", "too many tokens", "context_length")):
        return "context_overflow"
    if any(m in msg for m in ("content_filter", "content policy", "safety", "refused")):
        return "content_filter"
    if any(m in msg for m in TRANSIENT_ERROR_MARKERS):
        return "transient"
    if "cancel" in msg or "aborted" in msg:
        return "cancelled"
    return "provider_error"


def is_retryable(error_class: str) -> bool:
    return error_class == "transient"
