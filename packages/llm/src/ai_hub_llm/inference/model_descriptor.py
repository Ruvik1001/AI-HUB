"""Model Descriptor — measured facts vs quality estimates kept separate."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

from ai_hub_llm.contracts import ModelCapabilities
from ai_hub_llm.inference.negotiation import CONTRACT_SCHEMA_VERSION, schema_version_compatible
from ai_hub_llm.inference.provider import ProviderKind


class VerificationStatus(str, Enum):
    UNVERIFIED = "unverified"
    CHECKSUM_OK = "checksum_ok"
    RUNTIME_PROBED = "runtime_probed"
    FAILED = "failed"


class WeightFormat(str, Enum):
    GGUF = "gguf"
    SAFETENSORS = "safetensors"
    GGML = "ggml"
    ONNX = "onnx"
    REMOTE_API = "remote_api"  # no local weights
    UNKNOWN = "unknown"


@dataclass
class MeasuredResources:
    """Factual / measured resource characteristics (not marketing estimates)."""

    ram_mb: int | None = None
    vram_mb: int | None = None
    disk_bytes: int | None = None
    kv_cache_mb_estimate: int | None = None  # derived from formula when measured
    cpu_ok: bool = True
    gpu_ok: bool = False
    measurement_source: str = "declared"  # declared | probed | unknown

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> MeasuredResources:
        data = data or {}
        return cls(
            ram_mb=data.get("ram_mb"),
            vram_mb=data.get("vram_mb"),
            disk_bytes=data.get("disk_bytes"),
            kv_cache_mb_estimate=data.get("kv_cache_mb_estimate"),
            cpu_ok=bool(data.get("cpu_ok", True)),
            gpu_ok=bool(data.get("gpu_ok", False)),
            measurement_source=str(data.get("measurement_source") or "declared"),
        )


@dataclass
class QualityEstimate:
    """Evaluative scores by task type — never mixed into measured fields."""

    by_task: dict[str, float] = field(default_factory=dict)  # 0.0–1.0
    eval_suite: str | None = None
    evaluated_at: str | None = None
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "by_task": dict(self.by_task),
            "eval_suite": self.eval_suite,
            "evaluated_at": self.evaluated_at,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> QualityEstimate:
        data = data or {}
        by_task = {str(k): float(v) for k, v in (data.get("by_task") or {}).items()}
        return cls(
            by_task=by_task,
            eval_suite=data.get("eval_suite"),
            evaluated_at=data.get("evaluated_at"),
            notes=str(data.get("notes") or ""),
        )


@dataclass
class ModelDescriptor:
    """Location-agnostic model identity and facts for routing/catalog."""

    id: str  # logical id — not a filesystem path agents should hardcode
    name: str
    version: str
    source: str  # huggingface | ollama_library | vendor_api | local_path | unknown
    weight_format: WeightFormat = WeightFormat.UNKNOWN
    quantization: str | None = None  # e.g. Q4_K_M, fp16
    parameter_count: int | None = None
    supported_runtimes: list[str] = field(default_factory=list)  # llama.cpp | ollama | vllm | ...
    architecture: str | None = None  # llama | qwen | mistral | ...
    context_window: int = 0
    capabilities: ModelCapabilities = field(default_factory=ModelCapabilities)
    tool_calling: bool = False
    structured_output: bool = False
    measured: MeasuredResources = field(default_factory=MeasuredResources)
    license: str | None = None
    terms_of_use: str | None = None
    checksum_sha256: str | None = None
    platform_compatibility: list[str] = field(default_factory=list)  # win | linux | darwin | ...
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    quality: QualityEstimate = field(default_factory=QualityEstimate)
    executor_kinds: list[ProviderKind] = field(
        default_factory=lambda: [ProviderKind.CLOUD]
    )
    schema_version: int = CONTRACT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        # Keep capability flags and explicit fields consistent — never claim tools
        # if capabilities.tools is False.
        if self.tool_calling and not self.capabilities.tools:
            self.capabilities.tools = True
        if self.structured_output and not self.capabilities.structured_output:
            self.capabilities.structured_output = True
        if self.capabilities.context_window and not self.context_window:
            self.context_window = self.capabilities.context_window
        elif self.context_window and not self.capabilities.context_window:
            self.capabilities.context_window = self.context_window

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "source": self.source,
            "weight_format": self.weight_format.value,
            "quantization": self.quantization,
            "parameter_count": self.parameter_count,
            "supported_runtimes": list(self.supported_runtimes),
            "architecture": self.architecture,
            "context_window": self.context_window,
            "capabilities": self.capabilities.to_dict(),
            "tool_calling": self.tool_calling,
            "structured_output": self.structured_output,
            "measured": self.measured.to_dict(),
            "license": self.license,
            "terms_of_use": self.terms_of_use,
            "checksum_sha256": self.checksum_sha256,
            "platform_compatibility": list(self.platform_compatibility),
            "verification_status": self.verification_status.value,
            "quality": self.quality.to_dict(),
            "executor_kinds": [k.value for k in self.executor_kinds],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ModelDescriptor:
        raw_sv = data.get("schema_version", CONTRACT_SCHEMA_VERSION)
        sv = CONTRACT_SCHEMA_VERSION if raw_sv is None else int(raw_sv)
        if not schema_version_compatible(sv):
            raise ValueError(f"unsupported ModelDescriptor schema_version={sv}")
        caps_raw = data.get("capabilities") or {}
        caps = ModelCapabilities(
            tools=bool(caps_raw.get("tools")),
            streaming=bool(caps_raw.get("streaming")),
            vision=bool(caps_raw.get("vision")),
            structured_output=bool(caps_raw.get("structured_output")),
            reasoning=bool(caps_raw.get("reasoning")),
            privacy_local=bool(caps_raw.get("privacy_local")),
            context_window=int(caps_raw.get("context_window") or data.get("context_window") or 0),
            max_output_tokens=int(caps_raw.get("max_output_tokens") or 0),
        )
        wf = data.get("weight_format") or WeightFormat.UNKNOWN.value
        vs = data.get("verification_status") or VerificationStatus.UNVERIFIED.value
        kinds_raw = data.get("executor_kinds") or ["cloud"]
        kinds = [
            ProviderKind(k) if not isinstance(k, ProviderKind) else k for k in kinds_raw
        ]
        return cls(
            schema_version=sv,
            id=str(data.get("id") or ""),
            name=str(data.get("name") or data.get("id") or ""),
            version=str(data.get("version") or "0"),
            source=str(data.get("source") or "unknown"),
            weight_format=WeightFormat(wf) if not isinstance(wf, WeightFormat) else wf,
            quantization=data.get("quantization"),
            parameter_count=data.get("parameter_count"),
            supported_runtimes=[str(x) for x in (data.get("supported_runtimes") or [])],
            architecture=data.get("architecture"),
            context_window=int(data.get("context_window") or caps.context_window or 0),
            capabilities=caps,
            tool_calling=bool(data.get("tool_calling", caps.tools)),
            structured_output=bool(data.get("structured_output", caps.structured_output)),
            measured=MeasuredResources.from_dict(data.get("measured")),
            license=data.get("license"),
            terms_of_use=data.get("terms_of_use"),
            checksum_sha256=data.get("checksum_sha256"),
            platform_compatibility=[str(x) for x in (data.get("platform_compatibility") or [])],
            verification_status=VerificationStatus(vs)
            if not isinstance(vs, VerificationStatus)
            else vs,
            quality=QualityEstimate.from_dict(data.get("quality")),
            executor_kinds=kinds,
        )
