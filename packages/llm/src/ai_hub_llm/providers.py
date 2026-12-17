"""Model provider catalog + simple circuit breaker (OpenAI-compatible endpoints)."""

from __future__ import annotations

import time
from dataclasses import dataclass


@dataclass
class ProviderSpec:
    id: str
    name: str
    base_url_env: str
    api_key_env: str
    openai_compatible: bool = True
    supports_tools: bool = True
    supports_streaming: bool = True
    privacy_local: bool = False


PROVIDER_CATALOG: list[ProviderSpec] = [
    ProviderSpec("routerai", "RouterAI", "ROUTERAI_BASE_URL", "ROUTERAI_API_KEY"),
    ProviderSpec("qcode", "QCode", "QCODE_BASE_URL", "QCODE_API_KEY"),
    ProviderSpec("litellm", "LiteLLM", "LITELLM_BASE_URL", "LITELLM_API_KEY"),
    ProviderSpec("ollama", "Ollama", "OLLAMA_BASE_URL", "OLLAMA_API_KEY", privacy_local=True),
    ProviderSpec("vllm", "vLLM", "VLLM_BASE_URL", "VLLM_API_KEY", privacy_local=True),
    ProviderSpec("openai", "OpenAI", "OPENAI_BASE_URL", "OPENAI_API_KEY"),
    ProviderSpec("anthropic", "Anthropic", "ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY", openai_compatible=False),
    ProviderSpec("openrouter", "OpenRouter", "OPENROUTER_BASE_URL", "OPENROUTER_API_KEY"),
    ProviderSpec("deepseek", "DeepSeek", "DEEPSEEK_BASE_URL", "DEEPSEEK_API_KEY"),
    ProviderSpec("groq", "Groq", "GROQ_BASE_URL", "GROQ_API_KEY"),
]


@dataclass
class CircuitState:
    failures: int = 0
    open_until: float = 0.0
    last_error: str = ""


_CIRCUITS: dict[str, CircuitState] = {}


def circuit_allow(provider_id: str, *, fail_threshold: int = 5, cool_sec: float = 60.0) -> bool:
    st = _CIRCUITS.setdefault(provider_id, CircuitState())
    if st.open_until and time.time() < st.open_until:
        return False
    return True


def circuit_success(provider_id: str) -> None:
    _CIRCUITS[provider_id] = CircuitState()


def circuit_failure(provider_id: str, error: str = "", *, fail_threshold: int = 5, cool_sec: float = 60.0) -> None:
    st = _CIRCUITS.setdefault(provider_id, CircuitState())
    st.failures += 1
    st.last_error = error[:300]
    if st.failures >= fail_threshold:
        st.open_until = time.time() + cool_sec


def list_providers() -> list[dict]:
    return [
        {
            "id": p.id,
            "name": p.name,
            "openai_compatible": p.openai_compatible,
            "supports_tools": p.supports_tools,
            "privacy_local": p.privacy_local,
            "circuit_open": not circuit_allow(p.id),
        }
        for p in PROVIDER_CATALOG
    ]
