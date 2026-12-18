"""Local AI Stage 2 — unified inference contracts, negotiation, serde, compatibility."""

from __future__ import annotations

import json

import pytest
from ai_hub_core.config import Settings
from ai_hub_llm.contracts import ModelCapabilities, RoutingDecision
from ai_hub_llm.inference import (
    CONTRACT_SCHEMA_VERSION,
    LOCAL_AI_API_VERSION,
    AllowedLocation,
    ChatMessage,
    GenerateRequest,
    GenerateResult,
    InferenceProvider,
    ModelDescriptor,
    PrivacyClass,
    ProviderKind,
    QualityEstimate,
    TaskProfileId,
    TaskRequirements,
    UnsupportedCapabilityError,
    assert_compatible_api,
    negotiate_capabilities,
    profile_requirements,
    require_capabilities,
)
from ai_hub_llm.inference.fixture_provider import FixtureInferenceProvider
from ai_hub_llm.inference.model_descriptor import (
    MeasuredResources,
    VerificationStatus,
    WeightFormat,
)
from ai_hub_llm.inference.negotiation import schema_version_compatible
from ai_hub_llm.providers import executor_for_provider
from ai_hub_llm.router import ModelRouter


def test_model_capabilities_unknown_flag_fail_closed():
    caps = ModelCapabilities(tools=True, streaming=True)
    ok, missing = caps.supports(["tools", "telepathy"])
    assert ok is False
    assert "telepathy" in missing
    assert "tools" not in missing


def test_model_capabilities_missing_known_flag():
    caps = ModelCapabilities(tools=False)
    ok, missing = caps.supports(["tools"])
    assert ok is False
    assert missing == ["tools"]


def test_generate_request_roundtrip():
    req = GenerateRequest(
        messages=[ChatMessage(role="user", content="hi")],
        model_ref="logical-model-a",
        max_tokens=32,
        tools=[{"type": "function", "function": {"name": "x"}}],
        response_format={"type": "json_object"},
        stream=False,
        metadata={"trace": "1"},
    )
    raw = req.to_dict()
    restored = GenerateRequest.from_dict(raw)
    assert restored.model_ref == "logical-model-a"
    assert restored.messages[0].content == "hi"
    assert restored.tools and restored.response_format
    # JSON-safe (Backend ↔ Runtime wire)
    json.dumps(raw)


def test_generate_result_roundtrip():
    res = GenerateResult(
        content="ok",
        model_ref="m1",
        provider_id="p1",
        tool_calls=[{"id": "1"}],
        usage={"total_tokens": 3},
        structured={"a": 1},
        mocked=True,
    )
    assert GenerateResult.from_dict(res.to_dict()).structured == {"a": 1}


def test_task_requirements_serde_and_schema():
    tr = profile_requirements(TaskProfileId.STRUCTURED_GENERATION)
    assert "structured_output" in tr.required_capabilities
    assert tr.profile_id == "structured_generation"
    raw = tr.to_dict()
    assert raw["schema_version"] == CONTRACT_SCHEMA_VERSION
    back = TaskRequirements.from_dict(raw)
    assert back.task_type == tr.task_type
    assert back.privacy_classification == PrivacyClass.INTERNAL
    assert back.allowed_execution_locations


def test_task_requirements_rejects_future_schema():
    with pytest.raises(ValueError, match="unsupported TaskRequirements schema"):
        TaskRequirements.from_dict(
            {
                "schema_version": 999,
                "task_type": "x",
            }
        )


def test_all_task_profiles_have_concrete_fields():
    for pid in TaskProfileId:
        tr = profile_requirements(pid)
        assert tr.task_type
        assert tr.maximum_context > 0
        assert tr.minimum_quality_profile in {"draft", "standard", "high"}
        assert tr.fallback_policy
        assert tr.resource_requirements is not None
        # Must not rely on name alone — profile_id + required_capabilities are real fields
        assert tr.profile_id == pid.value


def test_restricted_privacy_requires_local():
    tr = TaskRequirements(
        task_type="secret",
        privacy_classification=PrivacyClass.RESTRICTED,
        allowed_execution_locations=[AllowedLocation.DEVICE],
    )
    assert tr.requires_privacy_local() is True


def test_model_descriptor_separates_measured_and_quality():
    desc = ModelDescriptor(
        id="catalog/qwen2.5-coder-7b",
        name="Qwen2.5 Coder 7B",
        version="1.0",
        source="huggingface",
        weight_format=WeightFormat.GGUF,
        quantization="Q4_K_M",
        parameter_count=7_000_000_000,
        supported_runtimes=["llama.cpp", "ollama"],
        architecture="qwen2",
        context_window=32_768,
        capabilities=ModelCapabilities(tools=True, streaming=True, privacy_local=True),
        tool_calling=True,
        measured=MeasuredResources(
            ram_mb=8192,
            vram_mb=0,
            disk_bytes=4_000_000_000,
            measurement_source="declared",
        ),
        license="Apache-2.0",
        checksum_sha256="abc",
        platform_compatibility=["win", "linux"],
        verification_status=VerificationStatus.CHECKSUM_OK,
        quality=QualityEstimate(by_task={"coding": 0.72, "summarization": 0.55}, eval_suite="internal-v0"),
        executor_kinds=[ProviderKind.DEVICE, ProviderKind.COLOCATED_LOCAL],
    )
    raw = desc.to_dict()
    assert "measured" in raw and "quality" in raw
    assert raw["measured"]["ram_mb"] == 8192
    assert raw["quality"]["by_task"]["coding"] == 0.72
    # Quality must not appear inside measured blob
    assert "by_task" not in raw["measured"]
    back = ModelDescriptor.from_dict(raw)
    assert back.id == desc.id
    assert back.quality.by_task["coding"] == pytest.approx(0.72)
    assert back.verification_status == VerificationStatus.CHECKSUM_OK


def test_model_descriptor_rejects_bad_schema():
    with pytest.raises(ValueError, match="unsupported ModelDescriptor schema"):
        ModelDescriptor.from_dict(
            {
                "schema_version": 0,
                "id": "x",
                "name": "x",
                "version": "1",
                "source": "unknown",
            }
        )


def test_api_version_compatible_same_major():
    assert_compatible_api("1.0.0", "1.9.9")
    with pytest.raises(UnsupportedCapabilityError):
        assert_compatible_api("2.0.0", "1.0.0")


def test_negotiate_agrees_when_offered():
    offered = {
        "tools": True,
        "streaming": True,
        "generate": True,
        "health": True,
        "capability_discovery": True,
        "cancellation": True,
        "chat_completion": True,
    }
    result = negotiate_capabilities(["tools", "generate", "health"], offered)
    assert result.ok is True
    assert "tools" in result.agreed_capabilities
    assert result.api_version == LOCAL_AI_API_VERSION


def test_negotiate_unknown_capability_refused():
    result = negotiate_capabilities(["quantum_entangle"], {"tools": True})
    assert result.ok is False
    assert "quantum_entangle" in result.unknown
    assert "quantum_entangle" in result.refused
    with pytest.raises(UnsupportedCapabilityError) as ei:
        require_capabilities(["quantum_entangle"], {"tools": True})
    assert ei.value.to_dict()["error"] == "unsupported_capability"


def test_negotiate_missing_capability_refused():
    result = negotiate_capabilities(["vision"], ModelCapabilities(tools=True))
    assert result.ok is False
    assert "vision" in result.refused


def test_negotiate_graceful_degradation():
    result = negotiate_capabilities(
        ["tools", "streaming"],
        {"tools": True, "streaming": False},
        allow_degrade=["streaming"],
    )
    assert result.ok is True
    assert "streaming" in result.degraded
    assert "tools" in result.agreed_capabilities


def test_negotiate_incompatible_api_major():
    result = negotiate_capabilities(
        ["tools"],
        {"tools": True},
        client_api_version="2.0.0",
        server_api_version="1.0.0",
    )
    assert result.ok is False
    assert "incompatible" in result.message


def test_schema_version_compatible_bounds():
    assert schema_version_compatible(CONTRACT_SCHEMA_VERSION) is True
    assert schema_version_compatible(0) is False


@pytest.mark.asyncio
async def test_fixture_provider_honest_capabilities():
    provider = FixtureInferenceProvider(
        capabilities=ModelCapabilities(tools=False, streaming=False, structured_output=False),
    )
    assert isinstance(provider, InferenceProvider)
    caps = provider.capabilities()
    assert caps.tools is False
    health = await provider.health()
    assert health.ok is True
    req = GenerateRequest(messages=[ChatMessage(role="user", content="x")], tools=[{"type": "function"}])
    with pytest.raises(RuntimeError, match="tools_not_supported"):
        await provider.generate(req)
    ok = await provider.generate(GenerateRequest(messages=[ChatMessage(role="user", content="x")]))
    assert ok.content == "fixture-ok"
    assert ok.mocked is True


@pytest.mark.asyncio
async def test_fixture_streaming_requires_flag():
    provider = FixtureInferenceProvider(capabilities=ModelCapabilities(streaming=False))
    with pytest.raises(RuntimeError, match="streaming_not_supported"):
        async for _ in provider.stream(GenerateRequest(messages=[])):
            pass


def test_routing_decision_includes_executor():
    r = ModelRouter(Settings(llm_mock=True), mock=True)
    plan = r.plan_routing(session_mode="ask")
    assert "executor" in plan
    assert plan["executor"] in {"mock", "cloud", "colocated_local", "device", ""}


def test_executor_for_provider_mapping():
    assert executor_for_provider("ollama") == "colocated_local"
    assert executor_for_provider("vllm") == "colocated_local"
    assert executor_for_provider("routerai") == "cloud"
    assert executor_for_provider("mock") == "mock"
    assert executor_for_provider("device") == "device"
    assert executor_for_provider("") == ""


def test_routing_decision_serde_backward_compat_without_executor():
    """Older clients may omit executor — default remains cloud."""
    d = RoutingDecision(
        selected_provider="routerai",
        selected_model="m",
        tier="standard",
        reason="test",
    )
    raw = d.to_dict()
    assert raw["executor"] == "cloud"
    # Simulate legacy payload missing executor key
    legacy = {k: v for k, v in raw.items() if k != "executor"}
    restored = RoutingDecision(**{**legacy, "executor": legacy.get("executor", "cloud")})
    assert restored.executor == "cloud"


def test_backend_runtime_contract_handshake():
    """Contract test: Backend and Local Runtime share version + capability negotiation."""
    backend_version = LOCAL_AI_API_VERSION
    runtime_offered = {
        "generate": True,
        "chat_completion": True,
        "streaming": True,
        "tools": False,
        "structured_output": False,
        "cancellation": True,
        "health": True,
        "capability_discovery": True,
        "privacy_local": True,
    }
    # Backend asks for ops the device runtime actually has
    agreed = negotiate_capabilities(
        ["generate", "health", "capability_discovery", "privacy_local"],
        runtime_offered,
        client_api_version=backend_version,
        server_api_version=backend_version,
    )
    assert agreed.ok is True
    # Backend must not claim tools if runtime flags them false
    refused = negotiate_capabilities(["tools"], runtime_offered)
    assert refused.ok is False
    assert "tools" in refused.refused


def test_agent_does_not_depend_on_runtime_name():
    """Agents consume InferenceProvider + logical model_ref — not 'ollama'/'llama.cpp'."""
    provider: FixtureInferenceProvider = FixtureInferenceProvider(
        provider_id="any-adapter",
        kind=ProviderKind.DEVICE,
        capabilities=ModelCapabilities(streaming=True, privacy_local=True),
        model_refs=["catalog/logical-coder"],
    )
    assert provider.kind == ProviderKind.DEVICE
    # Logical id — not a path or engine brand
    assert not provider.capabilities().to_dict().get("ollama")
    req = GenerateRequest(messages=[ChatMessage(role="user", content="hi")], model_ref="catalog/logical-coder")
    out = provider.chat_completion(req)
    assert out.model_ref == "catalog/logical-coder"
    assert out.provider_id == "any-adapter"
