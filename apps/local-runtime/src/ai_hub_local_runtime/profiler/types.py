"""Hardware profiler contracts — measured facts; unknown stays unknown."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

PROFILER_SCHEMA_VERSION = 1

PressureLevel = Literal["normal", "warn", "critical", "unknown"]


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clean(v) for v in obj]
    return obj


@dataclass
class MemoryInfo:
    total_mb: int | None = None
    available_mb: int | None = None
    free_mb: int | None = None
    used_mb: int | None = None
    swap_total_mb: int | None = None
    swap_used_mb: int | None = None
    commit_limit_mb: int | None = None
    commit_used_mb: int | None = None
    pressure: PressureLevel = "unknown"
    cgroup_limit_mb: int | None = None
    cgroup_usage_mb: int | None = None
    sources: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))


@dataclass
class CpuInfo:
    model: str | None = None
    arch: str | None = None
    physical_cores: int | None = None
    logical_cores: int | None = None
    load_1m: float | None = None
    load_percent: float | None = None
    instructions: list[str] = field(default_factory=list)
    temperature_c: float | None = None
    cgroup_quota_cores: float | None = None
    sources: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))


@dataclass
class GpuDevice:
    index: int
    name: str | None = None
    vendor: str | None = None  # nvidia | amd | apple | intel | unknown
    vram_total_mb: int | None = None  # None = unknown (never invent)
    vram_free_mb: int | None = None
    backend: str | None = None  # cuda | rocm | metal | vulkan | unknown
    unified_memory: bool = False
    driver_version: str | None = None
    source: str = "unknown"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d = _clean(asdict(self))
        # Explicit unknown markers for consumers that expect strings
        if self.vram_total_mb is None:
            d["vram_total_mb"] = "unknown"
        if self.vram_free_mb is None:
            d["vram_free_mb"] = "unknown"
        if self.vendor is None:
            d["vendor"] = "unknown"
        if self.backend is None:
            d["backend"] = "unknown"
        return d


@dataclass
class DiskInfo:
    free_mb: int | None = None
    total_mb: int | None = None
    path: str | None = None
    ok: bool = True
    detail: str = ""
    sources: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))


@dataclass
class ResourceSnapshot:
    """Point-in-time resource observation for scheduling / model re-eval."""

    at: float
    memory: MemoryInfo
    cpu: CpuInfo
    gpus: list[GpuDevice] = field(default_factory=list)
    disk: DiskInfo = field(default_factory=DiskInfo)
    os_name: str | None = None
    os_release: str | None = None
    machine: str | None = None
    conservative: bool = False
    schema_version: int = PROFILER_SCHEMA_VERSION
    sequence: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "sequence": self.sequence,
            "at": self.at,
            "os": self.os_name,
            "os_release": self.os_release,
            "machine": self.machine,
            "conservative": self.conservative,
            "memory": self.memory.to_dict(),
            "cpu": self.cpu.to_dict(),
            "gpus": [g.to_dict() for g in self.gpus],
            "disk": self.disk.to_dict(),
            "gpu": {
                "detected": bool(self.gpus),
                "devices": [g.to_dict() for g in self.gpus],
            },
        }


@dataclass
class BudgetDeduction:
    name: str
    mb: int
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ModelFitBudget:
    """Usable memory after reserves — never treat all available RAM as model-eligible."""

    available_ram_mb: int | None
    usable_ram_mb: int
    usable_vram_mb: int | None
    deductions: list[BudgetDeduction]
    required_ram_mb: int
    required_vram_mb: int
    fit_ram: bool
    fit_vram: bool
    fit: bool
    conservative: bool
    reason: str
    snapshot_sequence: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "available_ram_mb": self.available_ram_mb,
            "usable_ram_mb": self.usable_ram_mb,
            "usable_vram_mb": self.usable_vram_mb if self.usable_vram_mb is not None else "unknown",
            "deductions": [d.to_dict() for d in self.deductions],
            "required_ram_mb": self.required_ram_mb,
            "required_vram_mb": self.required_vram_mb,
            "fit_ram": self.fit_ram,
            "fit_vram": self.fit_vram,
            "fit": self.fit,
            "conservative": self.conservative,
            "reason": self.reason,
            "snapshot_sequence": self.snapshot_sequence,
        }
