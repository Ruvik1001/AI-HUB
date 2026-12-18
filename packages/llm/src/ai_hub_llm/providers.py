"""Model provider catalog, circuit breaker, truthful capability discovery."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any

from ai_hub_llm.contracts import ModelCapabilities
from ai_hub_llm.safety import hostname_only, key_fingerprint, validate_provider_base_url


@dataclass
class ProviderSpec:
    id: str
    name: str
    base_url_env: str
    api_key_env: str
    default_base_url: str = ""
    openai_compatible: bool = True
    supports_tools: bool = True
    supports_streaming: bool = True
    supports_vision: bool = False
    supports_structured_output: bool = False
    supports_reasoning: bool = False
    privacy_local: bool = False
    context_window_default: int = 128_000
    max_output_default: int = 8192
    # Known model ids this adapter is verified to route (not a marketing list)
    known_models: tuple[str, ...] = ()


PROVIDER_CATALOG: list[ProviderSpec] = [
    ProviderSpec(
        "routerai",
        "RouterAI",
        "ROUTERAI_BASE_URL",
        "ROUTERAI_API_KEY",
        default_base_url="https://routerai.ru/api/v1",
        supports_vision=True,
        supports_structured_output=True,
        known_models=(
            "openai/gpt-4o-mini",
            "openai/gpt-4.1-mini",
            "openai/gpt-4.1",
            "deepseek/deepseek-chat",
            "openai/text-embedding-3-small",
        ),
    ),
    ProviderSpec(
        "qcode",
        "QCode",
        "QCODE_BASE_URL",
        "QCODE_API_KEY",
        default_base_url="https://api.qcode.cc/openai/v1",
        supports_vision=False,
        known_models=("deepseek-v4.1-flash", "text-embedding-3-small"),
    ),
    ProviderSpec(
        "litellm",
        "LiteLLM",
        "LITELLM_BASE_URL",
        "LITELLM_API_KEY",
        default_base_url="http://localhost:4000",
        supports_vision=True,
        supports_structured_output=True,
    ),
    ProviderSpec(
        "ollama",
        "Ollama",
        "OLLAMA_BASE_URL",
        "OLLAMA_API_KEY",
        default_base_url="http://127.0.0.1:11434/v1",
        privacy_local=True,
        supports_vision=False,
        context_window_default=32_768,
    ),
    ProviderSpec(
        "vllm",
        "vLLM",
        "VLLM_BASE_URL",
        "VLLM_API_KEY",
        default_base_url="http://127.0.0.1:8000/v1",
        privacy_local=True,
    ),
    ProviderSpec(
        "openai",
        "OpenAI",
        "OPENAI_BASE_URL",
        "OPENAI_API_KEY",
        default_base_url="https://api.openai.com/v1",
        supports_vision=True,
        supports_structured_output=True,
        supports_reasoning=True,
    ),
    ProviderSpec(
        "anthropic",
        "Anthropic",
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_API_KEY",
        default_base_url="https://api.anthropic.com",
        openai_compatible=False,
        supports_tools=True,
        supports_vision=True,
        supports_streaming=True,
        # Native Messages API — not claimed via OpenAI-compat chat/completions path
        known_models=(),
    ),
    ProviderSpec(
        "openrouter",
        "OpenRouter",
        "OPENROUTER_BASE_URL",
        "OPENROUTER_API_KEY",
        default_base_url="https://openrouter.ai/api/v1",
        supports_vision=True,
        supports_structured_output=True,
    ),
    ProviderSpec(
        "deepseek",
        "DeepSeek",
        "DEEPSEEK_BASE_URL",
        "DEEPSEEK_API_KEY",
        default_base_url="https://api.deepseek.com/v1",
    ),
    ProviderSpec(
        "groq",
        "Groq",
        "GROQ_BASE_URL",
        "GROQ_API_KEY",
        default_base_url="https://api.groq.com/openai/v1",
        supports_vision=False,
    ),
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


def circuit_failure(
    provider_id: str, error: str = "", *, fail_threshold: int = 5, cool_sec: float = 60.0
) -> None:
    from ai_hub_llm.safety import redact_secrets

    st = _CIRCUITS.setdefault(provider_id, CircuitState())
    st.failures += 1
    st.last_error = redact_secrets(error, max_len=300)
    if st.failures >= fail_threshold:
        st.open_until = time.time() + cool_sec


def circuit_snapshot(provider_id: str) -> dict[str, Any]:
    st = _CIRCUITS.get(provider_id) or CircuitState()
    open_now = bool(st.open_until and time.time() < st.open_until)
    return {
        "open": open_now,
        "failures": st.failures,
        "open_until": st.open_until or None,
        "last_error": st.last_error or None,
    }


def get_spec(provider_id: str) -> ProviderSpec | None:
    for p in PROVIDER_CATALOG:
        if p.id == provider_id:
            return p
    return None


def executor_for_provider(provider_id: str) -> str:
    """Map catalog provider id to RoutingDecision.executor (ADR-002).

    Hub-host Ollama/vLLM remain ``colocated_local`` — not workstation ``device``.
    Device runtime adapters register separately when Stage 3+ lands.
    """
    pid = (provider_id or "").strip().lower()
    if not pid:
        return ""
    if pid == "mock":
        return "mock"
    if pid in {"device", "local_runtime", "workstation"}:
        return "device"
    spec = get_spec(pid)
    if spec and spec.privacy_local:
        return "colocated_local"
    return "cloud"


def capabilities_for(spec: ProviderSpec) -> ModelCapabilities:
    return ModelCapabilities(
        tools=spec.supports_tools and spec.openai_compatible,
        streaming=spec.supports_streaming,
        vision=spec.supports_vision and spec.openai_compatible,
        structured_output=spec.supports_structured_output and spec.openai_compatible,
        reasoning=spec.supports_reasoning,
        privacy_local=spec.privacy_local,
        context_window=spec.context_window_default,
        max_output_tokens=spec.max_output_default,
    )


def _env_key(name: str) -> str:
    return (os.getenv(name) or "").strip()


def _env_base(spec: ProviderSpec) -> str:
    return (_env_key(spec.base_url_env) or spec.default_base_url).rstrip("/")


def provider_configured(spec: ProviderSpec) -> bool:
    key = _env_key(spec.api_key_env)
    if spec.id == "ollama":
        # Local Ollama often needs no key
        return bool(_env_base(spec))
    if spec.id == "litellm":
        # LiteLLM may use a local dummy key — require base reachable intent
        return bool(key) and bool(_env_base(spec))
    return bool(key)


def list_providers() -> list[dict]:
    """Backward-compatible summary (no secrets). Prefer ``list_providers_status``."""
    return [
        {
            "id": p.id,
            "name": p.name,
            "openai_compatible": p.openai_compatible,
            "supports_tools": p.supports_tools and p.openai_compatible,
            "supports_vision": p.supports_vision and p.openai_compatible,
            "supports_streaming": p.supports_streaming,
            "privacy_local": p.privacy_local,
            "configured": provider_configured(p),
            "circuit_open": not circuit_allow(p.id),
        }
        for p in PROVIDER_CATALOG
    ]


def list_providers_status(*, include_unconfigured: bool = True) -> list[dict[str, Any]]:
    """Honest per-provider support/configuration for capabilities + admin UI."""
    out: list[dict[str, Any]] = []
    for p in PROVIDER_CATALOG:
        configured = provider_configured(p)
        if not include_unconfigured and not configured:
            continue
        base = _env_base(p)
        allow_local = p.privacy_local or p.id == "litellm"
        ok_url, url_err = validate_provider_base_url(
            base,
            allow_http_local=allow_local,
            allow_loopback=allow_local,
        )
        caps = capabilities_for(p)
        circ = circuit_snapshot(p.id)
        # Anthropic: catalog entry exists but OpenAI-compat chat path is not claimed
        adapter_ready = bool(p.openai_compatible) and configured and ok_url
        if p.id == "anthropic":
            adapter_ready = False  # native API not wired in ModelRouter chat/completions
        out.append(
            {
                "id": p.id,
                "name": p.name,
                "configured": configured,
                "adapter_ready": adapter_ready,
                "openai_compatible": p.openai_compatible,
                "supports_tools": caps.tools,
                "supports_vision": caps.vision,
                "supports_streaming": caps.streaming,
                "circuit_open": bool(circ.get("open")),
                "base_url_host": hostname_only(base),
                "base_url_ok": ok_url,
                "base_url_error": url_err,
                "key_fingerprint": key_fingerprint(_env_key(p.api_key_env)) if configured else None,
                "capabilities": caps.to_dict(),
                "known_models": list(p.known_models),
                "privacy_local": p.privacy_local,
                "circuit": circ,
                "limitations": _limitations(p, adapter_ready=adapter_ready, configured=configured),
            }
        )
    return out


def _limitations(
    spec: ProviderSpec, *, adapter_ready: bool, configured: bool
) -> list[str]:
    notes: list[str] = []
    if not spec.openai_compatible:
        notes.append("native_api_not_via_openai_compat_chat")
    if not configured:
        notes.append("api_key_not_configured")
    elif not adapter_ready:
        notes.append("not_in_active_router_chain" if spec.openai_compatible else "adapter_not_wired")
    if not spec.supports_vision:
        notes.append("no_vision")
    if not spec.supports_tools:
        notes.append("no_tools")
    if spec.privacy_local:
        notes.append("local_only_http_allowed")
    return notes


def active_router_providers(settings: Any) -> list[dict[str, Any]]:
    """Providers actually used by ModelRouter._provider_chain (keys from Settings)."""
    chain: list[dict[str, Any]] = []
    if getattr(settings, "routerai_api_key", None):
        chain.append({"id": "routerai", "base_url": settings.routerai_base_url})
    if getattr(settings, "qcode_api_key", None):
        chain.append({"id": "qcode", "base_url": settings.qcode_base_url})
    if getattr(settings, "litellm_api_key", None) and getattr(settings, "litellm_base_url", None):
        chain.append({"id": "litellm", "base_url": f"{settings.litellm_base_url.rstrip('/')}/v1"})
    # Optional OpenRouter via env even if not in Settings model yet
    if _env_key("OPENROUTER_API_KEY"):
        chain.append(
            {
                "id": "openrouter",
                "base_url": _env_key("OPENROUTER_BASE_URL") or "https://openrouter.ai/api/v1",
            }
        )
    return chain
