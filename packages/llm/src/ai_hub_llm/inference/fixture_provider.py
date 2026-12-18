"""In-process fixture InferenceProvider for contract tests — not production evidence."""

from __future__ import annotations

from typing import Any, AsyncIterator

from ai_hub_llm.contracts import ModelCapabilities
from ai_hub_llm.inference.provider import (
    GenerateRequest,
    GenerateResult,
    HealthStatus,
    ProviderKind,
)


class FixtureInferenceProvider:
    """Honest test double: only advertises capabilities passed at construction."""

    def __init__(
        self,
        *,
        provider_id: str = "fixture",
        kind: ProviderKind = ProviderKind.MOCK,
        capabilities: ModelCapabilities | None = None,
        healthy: bool = True,
        model_refs: list[str] | None = None,
        content: str = "fixture-ok",
    ) -> None:
        self._provider_id = provider_id
        self._kind = kind
        self._capabilities = capabilities or ModelCapabilities()
        self._healthy = healthy
        self._model_refs = list(model_refs or ["fixture-model"])
        self._content = content
        self._cancelled: set[str] = set()

    @property
    def provider_id(self) -> str:
        return self._provider_id

    @property
    def kind(self) -> ProviderKind:
        return self._kind

    def capabilities(self) -> ModelCapabilities:
        return self._capabilities

    async def health(self) -> HealthStatus:
        return HealthStatus(
            ok=self._healthy,
            provider_id=self._provider_id,
            detail="ok" if self._healthy else "unhealthy",
            model_refs_loaded=list(self._model_refs) if self._healthy else [],
        )

    async def generate(self, request: GenerateRequest) -> GenerateResult:
        if not self._healthy:
            raise RuntimeError("fixture_provider_unhealthy")
        if request.response_format and not self._capabilities.structured_output:
            raise RuntimeError("structured_output_not_supported")
        if request.tools and not self._capabilities.tools:
            raise RuntimeError("tools_not_supported")
        structured = None
        if request.response_format and self._capabilities.structured_output:
            structured = {"ok": True}
        tool_calls: list[dict[str, Any]] = []
        if request.tools and self._capabilities.tools:
            tool_calls = [{"id": "t1", "type": "function", "function": {"name": "noop", "arguments": "{}"}}]
        return GenerateResult(
            content=self._content,
            model_ref=request.model_ref or self._model_refs[0],
            provider_id=self._provider_id,
            finish_reason="stop",
            tool_calls=tool_calls,
            usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            structured=structured,
            mocked=True,
        )

    def chat_completion(self, request: GenerateRequest) -> GenerateResult:
        """Sync facade mirroring ``generate`` rules without requiring an event loop."""
        if not self._healthy:
            raise RuntimeError("fixture_provider_unhealthy")
        if request.response_format and not self._capabilities.structured_output:
            raise RuntimeError("structured_output_not_supported")
        if request.tools and not self._capabilities.tools:
            raise RuntimeError("tools_not_supported")
        structured = {"ok": True} if request.response_format and self._capabilities.structured_output else None
        tool_calls: list[dict[str, Any]] = []
        if request.tools and self._capabilities.tools:
            tool_calls = [
                {"id": "t1", "type": "function", "function": {"name": "noop", "arguments": "{}"}}
            ]
        return GenerateResult(
            content=self._content,
            model_ref=request.model_ref or self._model_refs[0],
            provider_id=self._provider_id,
            finish_reason="stop",
            tool_calls=tool_calls,
            usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            structured=structured,
            mocked=True,
        )

    async def stream(self, request: GenerateRequest) -> AsyncIterator[str]:
        if not self._capabilities.streaming:
            raise RuntimeError("streaming_not_supported")
        for ch in self._content:
            yield ch

    async def cancel(self, request_id: str) -> bool:
        self._cancelled.add(request_id)
        return True
