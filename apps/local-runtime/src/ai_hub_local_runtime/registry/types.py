"""Model registry types — catalog entries and install state."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class CatalogCategory(str, Enum):
    RECOMMENDED = "recommended"
    COMPACT = "compact"
    GENERAL = "general"
    CODING = "coding"
    REASONING = "reasoning"
    STRUCTURED = "structured"
    CLASSIFICATION = "classification"
    EXTRACTION = "extraction"
    USER = "user"


class InstallState(str, Enum):
    NOT_INSTALLED = "not_installed"
    DOWNLOADING = "downloading"
    VERIFYING = "verifying"
    INSTALLED = "installed"
    FAILED = "failed"
    PARTIAL = "partial"


@dataclass
class CatalogEntry:
    """One catalog row — loaded from JSON, not hardcoded in Python."""

    id: str
    name: str
    version: str
    categories: list[str] = field(default_factory=list)
    size_bytes: int = 0
    quantization: str | None = None
    weight_format: str = "gguf"  # gguf | remote_api | unknown
    supported_runtimes: list[str] = field(default_factory=list)  # llamacpp | ollama | fixture
    context_window: int = 0
    capabilities: dict[str, bool] = field(default_factory=dict)
    ram_mb_estimate: int | None = None
    vram_mb_estimate: int | None = None
    cpu_requirements: str | None = None
    quality_by_task: dict[str, float] = field(default_factory=dict)
    license: str | None = None
    license_url: str | None = None
    requires_license_accept: bool = False
    source_url: str | None = None  # HTTPS download or ollama://name
    checksum_sha256: str | None = None
    notes: list[str] = field(default_factory=list)
    recommended: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CatalogEntry:
        return cls(
            id=str(data.get("id") or ""),
            name=str(data.get("name") or data.get("id") or ""),
            version=str(data.get("version") or "0"),
            categories=[str(x) for x in (data.get("categories") or [])],
            size_bytes=int(data.get("size_bytes") or 0),
            quantization=data.get("quantization"),
            weight_format=str(data.get("weight_format") or "unknown"),
            supported_runtimes=[str(x) for x in (data.get("supported_runtimes") or [])],
            context_window=int(data.get("context_window") or 0),
            capabilities={str(k): bool(v) for k, v in (data.get("capabilities") or {}).items()},
            ram_mb_estimate=data.get("ram_mb_estimate"),
            vram_mb_estimate=data.get("vram_mb_estimate"),
            cpu_requirements=data.get("cpu_requirements"),
            quality_by_task={str(k): float(v) for k, v in (data.get("quality_by_task") or {}).items()},
            license=data.get("license"),
            license_url=data.get("license_url"),
            requires_license_accept=bool(data.get("requires_license_accept")),
            source_url=data.get("source_url"),
            checksum_sha256=(str(data["checksum_sha256"]).lower() if data.get("checksum_sha256") else None),
            notes=[str(x) for x in (data.get("notes") or [])],
            recommended=bool(data.get("recommended")),
        )


@dataclass
class InstalledModel:
    id: str
    name: str
    version: str
    weight_format: str
    path: str
    size_bytes: int
    checksum_sha256: str | None
    license: str | None
    source: str  # catalog | user_file | user_url
    installed_at: float
    compatible_runtimes: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    state: str = InstallState.INSTALLED.value

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InstalledModel:
        return cls(
            id=str(data.get("id") or ""),
            name=str(data.get("name") or ""),
            version=str(data.get("version") or "0"),
            weight_format=str(data.get("weight_format") or "unknown"),
            path=str(data.get("path") or ""),
            size_bytes=int(data.get("size_bytes") or 0),
            checksum_sha256=data.get("checksum_sha256"),
            license=data.get("license"),
            source=str(data.get("source") or "catalog"),
            installed_at=float(data.get("installed_at") or 0),
            compatible_runtimes=[str(x) for x in (data.get("compatible_runtimes") or [])],
            limitations=[str(x) for x in (data.get("limitations") or [])],
            state=str(data.get("state") or InstallState.INSTALLED.value),
        )


@dataclass
class InstallPreview:
    entry_id: str
    name: str
    version: str
    download_bytes: int
    install_bytes: int
    free_disk_bytes: int
    checksum_sha256: str | None
    license: str | None
    license_url: str | None
    requires_license_accept: bool
    source_url: str | None
    compatible: bool
    limitations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class InstallJob:
    job_id: str
    model_id: str
    state: str
    bytes_done: int = 0
    bytes_total: int = 0
    error: str | None = None
    cancel_requested: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StorageInfo:
    models_dir: str
    cache_dir: str
    models_bytes: int
    cache_bytes: int
    free_bytes: int
    total_bytes: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
