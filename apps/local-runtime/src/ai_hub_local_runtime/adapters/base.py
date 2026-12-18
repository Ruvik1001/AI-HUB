"""Adapter SPI — wraps engine-specific HTTP; exposes InferenceProvider-shaped ops."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from ai_hub_llm.contracts import ModelCapabilities
from ai_hub_llm.inference.provider import (
    GenerateRequest,
    GenerateResult,
    HealthStatus,
    ProviderKind,
)


@dataclass
class AdapterStatus:
    name: str
    ready: bool
    detail: str = ""
    models: list[str] = field(default_factory=list)
    resources: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "ready": self.ready,
            "detail": self.detail,
            "models": list(self.models),
            "resources": dict(self.resources),
        }


class InferenceAdapter(ABC):
    """One engine backend. Failures must stay inside the adapter — not crash Runtime."""

    name: str

    @abstractmethod
    def capabilities(self) -> ModelCapabilities: ...

    @abstractmethod
    async def start(self) -> None: ...

    @abstractmethod
    async def stop(self) -> None: ...

    @abstractmethod
    async def health(self) -> HealthStatus: ...

    @abstractmethod
    async def status(self) -> AdapterStatus: ...

    @abstractmethod
    async def list_models(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def load_model(self, model_ref: str) -> None: ...

    @abstractmethod
    async def unload_model(self, model_ref: str) -> None: ...

    @abstractmethod
    async def generate(self, request: GenerateRequest) -> GenerateResult: ...

    @abstractmethod
    async def stream(self, request: GenerateRequest) -> AsyncIterator[str]: ...

    @abstractmethod
    async def cancel(self, request_id: str) -> bool: ...

    @property
    def kind(self) -> ProviderKind:
        return ProviderKind.DEVICE
