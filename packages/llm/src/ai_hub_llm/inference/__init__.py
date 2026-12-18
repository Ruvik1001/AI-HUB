"""Local AI / unified inference contracts (Stage 2).

Agents depend on ``InferenceProvider`` + ``TaskRequirements`` — never on a
concrete runtime name or on-disk model filename.
"""

from ai_hub_llm.inference.model_descriptor import (
    MeasuredResources,
    ModelDescriptor,
    QualityEstimate,
)
from ai_hub_llm.inference.negotiation import (
    CONTRACT_SCHEMA_VERSION,
    LOCAL_AI_API_VERSION,
    NegotiationResult,
    UnsupportedCapabilityError,
    assert_compatible_api,
    negotiate_capabilities,
    require_capabilities,
)
from ai_hub_llm.inference.profiles import TASK_PROFILES, TaskProfileId, profile_requirements
from ai_hub_llm.inference.provider import (
    ChatMessage,
    GenerateRequest,
    GenerateResult,
    HealthStatus,
    InferenceProvider,
    ProviderKind,
)
from ai_hub_llm.inference.task_requirements import (
    AllowedLocation,
    CostPreference,
    FallbackPolicy,
    LatencyPreference,
    PrivacyClass,
    ResourceRequirements,
    TaskRequirements,
)

__all__ = [
    "AllowedLocation",
    "CONTRACT_SCHEMA_VERSION",
    "ChatMessage",
    "CostPreference",
    "FallbackPolicy",
    "GenerateRequest",
    "GenerateResult",
    "HealthStatus",
    "InferenceProvider",
    "LatencyPreference",
    "LOCAL_AI_API_VERSION",
    "MeasuredResources",
    "ModelDescriptor",
    "NegotiationResult",
    "PrivacyClass",
    "ProviderKind",
    "QualityEstimate",
    "ResourceRequirements",
    "TASK_PROFILES",
    "TaskProfileId",
    "TaskRequirements",
    "UnsupportedCapabilityError",
    "assert_compatible_api",
    "negotiate_capabilities",
    "profile_requirements",
    "require_capabilities",
]
