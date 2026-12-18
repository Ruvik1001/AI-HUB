"""Named task profiles with concrete TaskRequirements — not string labels alone."""

from __future__ import annotations

from enum import Enum

from ai_hub_llm.inference.task_requirements import (
    AllowedLocation,
    CostPreference,
    FallbackPolicy,
    LatencyPreference,
    PrivacyClass,
    ResourceRequirements,
    TaskRequirements,
)


class TaskProfileId(str, Enum):
    CLASSIFICATION = "classification"
    EXTRACTION = "extraction"
    SUMMARIZATION = "summarization"
    ROUTING = "routing"
    CODING = "coding"
    CODE_REASONING = "code_reasoning"
    PLANNING = "planning"
    GENERAL_REASONING = "general_reasoning"
    STRUCTURED_GENERATION = "structured_generation"
    TOOL_EXECUTION = "tool_execution"


def _resolve_profile_id(profile: TaskProfileId | str) -> TaskProfileId:
    if isinstance(profile, TaskProfileId):
        return profile
    return TaskProfileId(str(profile))


def profile_requirements(profile: TaskProfileId | str) -> TaskRequirements:
    pid = _resolve_profile_id(profile)
    # Build per call so profile_id matches the requested id (not a shared mutable dict).
    specs: dict[TaskProfileId, TaskRequirements] = {
        TaskProfileId.CLASSIFICATION: TaskRequirements(
            task_type="classification",
            required_capabilities=[],
            expected_input_formats=["text"],
            expected_output_formats=["label", "json"],
            maximum_context=8192,
            minimum_quality_profile="draft",
            latency_preference=LatencyPreference.LOW,
            cost_preference=CostPreference.MINIMIZE,
            privacy_classification=PrivacyClass.INTERNAL,
            allowed_execution_locations=[AllowedLocation.ANY],
            fallback_policy=FallbackPolicy.CLOUD_OK,
            resource_requirements=ResourceRequirements(min_ram_mb=512),
            profile_id=TaskProfileId.CLASSIFICATION.value,
        ),
        TaskProfileId.EXTRACTION: TaskRequirements(
            task_type="extraction",
            required_capabilities=["structured_output"],
            expected_input_formats=["text", "json"],
            expected_output_formats=["json"],
            maximum_context=32_768,
            minimum_quality_profile="standard",
            latency_preference=LatencyPreference.BALANCED,
            cost_preference=CostPreference.BALANCED,
            privacy_classification=PrivacyClass.INTERNAL,
            allowed_execution_locations=[AllowedLocation.ANY],
            fallback_policy=FallbackPolicy.CLOUD_OK,
            resource_requirements=ResourceRequirements(min_ram_mb=1024),
            profile_id=TaskProfileId.EXTRACTION.value,
        ),
        TaskProfileId.SUMMARIZATION: TaskRequirements(
            task_type="summarization",
            required_capabilities=[],
            expected_input_formats=["text"],
            expected_output_formats=["text"],
            maximum_context=65_536,
            minimum_quality_profile="standard",
            latency_preference=LatencyPreference.BALANCED,
            cost_preference=CostPreference.BALANCED,
            privacy_classification=PrivacyClass.INTERNAL,
            allowed_execution_locations=[AllowedLocation.ANY],
            fallback_policy=FallbackPolicy.CLOUD_OK,
            resource_requirements=ResourceRequirements(min_ram_mb=2048),
            profile_id=TaskProfileId.SUMMARIZATION.value,
        ),
        TaskProfileId.ROUTING: TaskRequirements(
            task_type="routing",
            required_capabilities=[],
            expected_input_formats=["text"],
            expected_output_formats=["label", "json"],
            maximum_context=4096,
            minimum_quality_profile="draft",
            latency_preference=LatencyPreference.LOW,
            cost_preference=CostPreference.MINIMIZE,
            privacy_classification=PrivacyClass.INTERNAL,
            allowed_execution_locations=[AllowedLocation.ANY],
            fallback_policy=FallbackPolicy.FAIL,
            resource_requirements=ResourceRequirements(min_ram_mb=512),
            profile_id=TaskProfileId.ROUTING.value,
        ),
        TaskProfileId.CODING: TaskRequirements(
            task_type="coding",
            required_capabilities=["tools"],
            expected_input_formats=["text", "code"],
            expected_output_formats=["code", "text"],
            maximum_context=32_768,
            minimum_quality_profile="standard",
            latency_preference=LatencyPreference.BALANCED,
            cost_preference=CostPreference.BALANCED,
            privacy_classification=PrivacyClass.CONFIDENTIAL,
            allowed_execution_locations=[
                AllowedLocation.DEVICE,
                AllowedLocation.COLOCATED_LOCAL,
                AllowedLocation.CLOUD,
            ],
            fallback_policy=FallbackPolicy.CLOUD_OK,
            resource_requirements=ResourceRequirements(min_ram_mb=4096, prefer_gpu=True),
            profile_id=TaskProfileId.CODING.value,
        ),
        TaskProfileId.CODE_REASONING: TaskRequirements(
            task_type="code_reasoning",
            required_capabilities=["reasoning"],
            expected_input_formats=["text", "code"],
            expected_output_formats=["text", "code"],
            maximum_context=65_536,
            minimum_quality_profile="high",
            latency_preference=LatencyPreference.QUALITY,
            cost_preference=CostPreference.QUALITY,
            privacy_classification=PrivacyClass.CONFIDENTIAL,
            allowed_execution_locations=[AllowedLocation.ANY],
            fallback_policy=FallbackPolicy.CLOUD_OK,
            resource_requirements=ResourceRequirements(min_ram_mb=8192, prefer_gpu=True),
            profile_id=TaskProfileId.CODE_REASONING.value,
        ),
        TaskProfileId.PLANNING: TaskRequirements(
            task_type="planning",
            required_capabilities=[],
            expected_input_formats=["text"],
            expected_output_formats=["text", "json"],
            maximum_context=32_768,
            minimum_quality_profile="standard",
            latency_preference=LatencyPreference.BALANCED,
            cost_preference=CostPreference.BALANCED,
            privacy_classification=PrivacyClass.INTERNAL,
            allowed_execution_locations=[AllowedLocation.ANY],
            fallback_policy=FallbackPolicy.CLOUD_OK,
            resource_requirements=ResourceRequirements(min_ram_mb=2048),
            profile_id=TaskProfileId.PLANNING.value,
        ),
        TaskProfileId.GENERAL_REASONING: TaskRequirements(
            task_type="general_reasoning",
            required_capabilities=["reasoning"],
            expected_input_formats=["text"],
            expected_output_formats=["text"],
            maximum_context=32_768,
            minimum_quality_profile="high",
            latency_preference=LatencyPreference.QUALITY,
            cost_preference=CostPreference.QUALITY,
            privacy_classification=PrivacyClass.INTERNAL,
            allowed_execution_locations=[AllowedLocation.ANY],
            fallback_policy=FallbackPolicy.CLOUD_OK,
            resource_requirements=ResourceRequirements(min_ram_mb=4096),
            profile_id=TaskProfileId.GENERAL_REASONING.value,
        ),
        TaskProfileId.STRUCTURED_GENERATION: TaskRequirements(
            task_type="structured_generation",
            required_capabilities=["structured_output"],
            expected_input_formats=["text", "json"],
            expected_output_formats=["json"],
            maximum_context=16_384,
            minimum_quality_profile="standard",
            latency_preference=LatencyPreference.BALANCED,
            cost_preference=CostPreference.BALANCED,
            privacy_classification=PrivacyClass.INTERNAL,
            allowed_execution_locations=[AllowedLocation.ANY],
            fallback_policy=FallbackPolicy.FAIL,
            resource_requirements=ResourceRequirements(min_ram_mb=2048),
            profile_id=TaskProfileId.STRUCTURED_GENERATION.value,
        ),
        TaskProfileId.TOOL_EXECUTION: TaskRequirements(
            task_type="tool_execution",
            required_capabilities=["tools"],
            expected_input_formats=["text", "json"],
            expected_output_formats=["tool_calls", "text"],
            maximum_context=32_768,
            minimum_quality_profile="standard",
            latency_preference=LatencyPreference.BALANCED,
            cost_preference=CostPreference.BALANCED,
            privacy_classification=PrivacyClass.INTERNAL,
            allowed_execution_locations=[AllowedLocation.CLOUD, AllowedLocation.DEVICE],
            fallback_policy=FallbackPolicy.CLOUD_OK,
            resource_requirements=ResourceRequirements(min_ram_mb=2048),
            profile_id=TaskProfileId.TOOL_EXECUTION.value,
        ),
    }
    return specs[pid]


TASK_PROFILES: dict[str, TaskRequirements] = {
    p.value: profile_requirements(p) for p in TaskProfileId
}
