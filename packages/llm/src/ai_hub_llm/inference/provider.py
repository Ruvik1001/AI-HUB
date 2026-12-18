"""Unified inference provider protocol — cloud, colocated, or workstation device."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, AsyncIterator, Protocol, runtime_checkable

from ai_hub_llm.contracts import ModelCapabilities


class ProviderKind(str, Enum):
    CLOUD = "cloud"
    COLOCATED_LOCAL = "colocated_local"  # Ollama/vLLM on Hub host
    DEVICE = "device"  # workstation Local Inference Runtime
    MOCK = "mock"  # test/dev only — never claim as production evidence


@dataclass
class ChatMessage:
    role: str
    content: str
    name: str | None = None
    tool_call_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = {"role": self.role, "content": self.content}
        if self.name is not None:
            d["name"] = self.name
        if self.tool_call_id is not None:
            d["tool_call_id"] = self.tool_call_id
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChatMessage:
        return cls(
            role=str(data.get("role") or "user"),
            content=str(data.get("content") or ""),
            name=data.get("name"),
            tool_call_id=data.get("tool_call_id"),
        )


@dataclass
class GenerateRequest:
    """Normalized generation request — location-agnostic."""

    messages: list[ChatMessage]
    model_ref: str | None = None  # logical id, not filesystem path
    max_tokens: int | None = None
    temperature: float | None = None
    tools: list[dict[str, Any]] | None = None
    response_format: dict[str, Any] | None = None  # structured output hint
    stream: bool = False
    cancel_event: Any | None = None  # optional asyncio.Event
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "messages": [m.to_dict() for m in self.messages],
            "model_ref": self.model_ref,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "tools": self.tools,
            "response_format": self.response_format,
            "stream": self.stream,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GenerateRequest:
        msgs = [ChatMessage.from_dict(m) for m in (data.get("messages") or []) if isinstance(m, dict)]
        return cls(
            messages=msgs,
            model_ref=data.get("model_ref"),
            max_tokens=data.get("max_tokens"),
            temperature=data.get("temperature"),
            tools=data.get("tools"),
            response_format=data.get("response_format"),
            stream=bool(data.get("stream")),
            metadata=dict(data.get("metadata") or {}),
        )


@dataclass
class GenerateResult:
    content: str
    model_ref: str
    provider_id: str
    finish_reason: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    usage: dict[str, Any] = field(default_factory=dict)
    structured: dict[str, Any] | None = None
    mocked: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GenerateResult:
        return cls(
            content=str(data.get("content") or ""),
            model_ref=str(data.get("model_ref") or ""),
            provider_id=str(data.get("provider_id") or ""),
            finish_reason=data.get("finish_reason"),
            tool_calls=list(data.get("tool_calls") or []),
            usage=dict(data.get("usage") or {}),
            structured=data.get("structured"),
            mocked=bool(data.get("mocked")),
        )


@dataclass
class HealthStatus:
    ok: bool
    provider_id: str
    detail: str = ""
    model_refs_loaded: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@runtime_checkable
class InferenceProvider(Protocol):
    """Agents talk only to this protocol — never to Ollama/llama.cpp/cloud SDK types."""

    @property
    def provider_id(self) -> str: ...

    @property
    def kind(self) -> ProviderKind: ...

    def capabilities(self) -> ModelCapabilities:
        """Honest flags only — never advertise unsupported ops."""
        ...

    async def health(self) -> HealthStatus: ...

    async def generate(self, request: GenerateRequest) -> GenerateResult: ...

    def chat_completion(self, request: GenerateRequest) -> Any:
        """Sync facade optional; prefer ``generate``."""
        ...

    async def stream(self, request: GenerateRequest) -> AsyncIterator[str]: ...

    async def cancel(self, request_id: str) -> bool: ...
