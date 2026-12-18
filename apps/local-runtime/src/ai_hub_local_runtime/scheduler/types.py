"""Scheduler / residency selection contracts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class SelectionPolicy(str, Enum):
    AUTO = "auto"
    PERFORMANCE = "performance"
    ECONOMY = "economy"
    PRIVACY_FIRST = "privacy_first"  # never cloud
    MANUAL = "manual"
    CLOUD_ONLY = "cloud_only"


class TaskPriority(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


PRIORITY_WEIGHT: dict[str, int] = {
    TaskPriority.LOW.value: 1,
    TaskPriority.NORMAL.value: 5,
    TaskPriority.HIGH.value: 10,
    TaskPriority.CRITICAL.value: 20,
}


@dataclass
class ModelCandidate:
    """Selectable model — logical id, not a hardcoded brand string agents depend on."""

    model_id: str
    name: str
    version: str = "0"
    weight_format: str = "gguf"
    quantization: str | None = None
    parameter_count: int | None = None
    size_bytes: int = 0
    context_window: int = 4096
    ram_mb_estimate: int | None = None  # catalog declared
    vram_mb_estimate: int | None = None
    quality_by_task: dict[str, float] = field(default_factory=dict)
    supported_runtimes: list[str] = field(default_factory=list)
    capabilities: dict[str, bool] = field(default_factory=dict)
    architecture: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ModelCandidate:
        return cls(
            model_id=str(data.get("model_id") or data.get("id") or ""),
            name=str(data.get("name") or ""),
            version=str(data.get("version") or "0"),
            weight_format=str(data.get("weight_format") or "gguf"),
            quantization=data.get("quantization"),
            parameter_count=data.get("parameter_count"),
            size_bytes=int(data.get("size_bytes") or 0),
            context_window=int(data.get("context_window") or 4096),
            ram_mb_estimate=data.get("ram_mb_estimate"),
            vram_mb_estimate=data.get("vram_mb_estimate"),
            quality_by_task={str(k): float(v) for k, v in (data.get("quality_by_task") or {}).items()},
            supported_runtimes=[str(x) for x in (data.get("supported_runtimes") or [])],
            capabilities={str(k): bool(v) for k, v in (data.get("capabilities") or {}).items()},
            architecture=data.get("architecture"),
        )


@dataclass
class MemoryEstimate:
    weights_mb: int
    kv_cache_mb: int
    runtime_overhead_mb: int
    work_buffers_mb: int
    offload_vram_mb: int
    total_ram_mb: int
    total_vram_mb: int
    conservative: bool
    formula: str
    sources: list[str] = field(default_factory=list)
    observed_correction: float = 1.0  # multiplier from local observations

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SelectionDecision:
    selected_model_id: str | None
    policy: str
    task_type: str
    estimate: MemoryEstimate | None
    usable_ram_mb: int
    usable_vram_mb: int | None
    rejected: list[dict[str, str]] = field(default_factory=list)
    reason: str = ""
    cloud_fallback_allowed: bool = False
    cloud_fallback_suggested: bool = False
    snapshot_sequence: int = 0
    hysteresis_kept_previous: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_model_id": self.selected_model_id,
            "policy": self.policy,
            "task_type": self.task_type,
            "estimate": self.estimate.to_dict() if self.estimate else None,
            "usable_ram_mb": self.usable_ram_mb,
            "usable_vram_mb": self.usable_vram_mb if self.usable_vram_mb is not None else "unknown",
            "rejected": list(self.rejected),
            "reason": self.reason,
            "cloud_fallback_allowed": self.cloud_fallback_allowed,
            "cloud_fallback_suggested": self.cloud_fallback_suggested,
            "snapshot_sequence": self.snapshot_sequence,
            "hysteresis_kept_previous": self.hysteresis_kept_previous,
        }


@dataclass
class Reservation:
    lease_id: str
    model_id: str
    ram_mb: int
    vram_mb: int
    priority: str
    acquired_at: float
    expires_at: float
    generation_active: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
