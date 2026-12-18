"""Typed task requirements for location-agnostic routing."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

from ai_hub_llm.inference.negotiation import CONTRACT_SCHEMA_VERSION


class LatencyPreference(str, Enum):
    LOW = "low"
    BALANCED = "balanced"
    QUALITY = "quality"


class CostPreference(str, Enum):
    MINIMIZE = "minimize"
    BALANCED = "balanced"
    QUALITY = "quality"


class PrivacyClass(str, Enum):
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"  # must not leave device


class AllowedLocation(str, Enum):
    CLOUD = "cloud"
    COLOCATED_LOCAL = "colocated_local"
    DEVICE = "device"
    ANY = "any"


class FallbackPolicy(str, Enum):
    FAIL = "fail"
    CLOUD_OK = "cloud_ok"
    DEVICE_THEN_CLOUD = "device_then_cloud"
    LOCAL_ONLY = "local_only"  # colocated or device; never cloud


@dataclass
class ResourceRequirements:
    min_ram_mb: int = 0
    min_vram_mb: int = 0
    prefer_gpu: bool = False
    max_wall_sec: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ResourceRequirements:
        data = data or {}
        return cls(
            min_ram_mb=int(data.get("min_ram_mb") or 0),
            min_vram_mb=int(data.get("min_vram_mb") or 0),
            prefer_gpu=bool(data.get("prefer_gpu")),
            max_wall_sec=data.get("max_wall_sec"),
        )


@dataclass
class TaskRequirements:
    task_type: str
    required_capabilities: list[str] = field(default_factory=list)
    expected_input_formats: list[str] = field(default_factory=lambda: ["text"])
    expected_output_formats: list[str] = field(default_factory=lambda: ["text"])
    maximum_context: int = 8192
    minimum_quality_profile: str = "standard"  # draft | standard | high
    latency_preference: LatencyPreference = LatencyPreference.BALANCED
    cost_preference: CostPreference = CostPreference.BALANCED
    privacy_classification: PrivacyClass = PrivacyClass.INTERNAL
    allowed_execution_locations: list[AllowedLocation] = field(
        default_factory=lambda: [AllowedLocation.ANY]
    )
    fallback_policy: FallbackPolicy = FallbackPolicy.CLOUD_OK
    resource_requirements: ResourceRequirements = field(default_factory=ResourceRequirements)
    profile_id: str | None = None
    schema_version: int = CONTRACT_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "task_type": self.task_type,
            "required_capabilities": list(self.required_capabilities),
            "expected_input_formats": list(self.expected_input_formats),
            "expected_output_formats": list(self.expected_output_formats),
            "maximum_context": self.maximum_context,
            "minimum_quality_profile": self.minimum_quality_profile,
            "latency_preference": self.latency_preference.value,
            "cost_preference": self.cost_preference.value,
            "privacy_classification": self.privacy_classification.value,
            "allowed_execution_locations": [x.value for x in self.allowed_execution_locations],
            "fallback_policy": self.fallback_policy.value,
            "resource_requirements": self.resource_requirements.to_dict(),
            "profile_id": self.profile_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TaskRequirements:
        from ai_hub_llm.inference.negotiation import schema_version_compatible

        raw_sv = data.get("schema_version", CONTRACT_SCHEMA_VERSION)
        sv = CONTRACT_SCHEMA_VERSION if raw_sv is None else int(raw_sv)
        if not schema_version_compatible(sv):
            raise ValueError(f"unsupported TaskRequirements schema_version={sv}")
        locs = [
            AllowedLocation(x) if not isinstance(x, AllowedLocation) else x
            for x in (data.get("allowed_execution_locations") or ["any"])
        ]
        return cls(
            schema_version=sv,
            task_type=str(data.get("task_type") or "general"),
            required_capabilities=[str(x) for x in (data.get("required_capabilities") or [])],
            expected_input_formats=[str(x) for x in (data.get("expected_input_formats") or ["text"])],
            expected_output_formats=[
                str(x) for x in (data.get("expected_output_formats") or ["text"])
            ],
            maximum_context=int(data.get("maximum_context") or 8192),
            minimum_quality_profile=str(data.get("minimum_quality_profile") or "standard"),
            latency_preference=LatencyPreference(
                data.get("latency_preference") or LatencyPreference.BALANCED.value
            ),
            cost_preference=CostPreference(
                data.get("cost_preference") or CostPreference.BALANCED.value
            ),
            privacy_classification=PrivacyClass(
                data.get("privacy_classification") or PrivacyClass.INTERNAL.value
            ),
            allowed_execution_locations=locs,
            fallback_policy=FallbackPolicy(
                data.get("fallback_policy") or FallbackPolicy.CLOUD_OK.value
            ),
            resource_requirements=ResourceRequirements.from_dict(
                data.get("resource_requirements")
            ),
            profile_id=data.get("profile_id"),
        )

    def requires_privacy_local(self) -> bool:
        if self.privacy_classification == PrivacyClass.RESTRICTED:
            return True
        if self.fallback_policy == FallbackPolicy.LOCAL_ONLY:
            return True
        return "privacy_local" in [c.lower() for c in self.required_capabilities]
