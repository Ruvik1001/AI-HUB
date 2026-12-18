"""Select adapter by config — agents never import these classes directly."""

from __future__ import annotations

from ai_hub_local_runtime.adapters.base import InferenceAdapter
from ai_hub_local_runtime.adapters.fixture import FixtureAdapter
from ai_hub_local_runtime.adapters.llamacpp import LlamaCppAdapter
from ai_hub_local_runtime.adapters.ollama import OllamaAdapter
from ai_hub_local_runtime.config import RuntimeConfig
from ai_hub_local_runtime.process_manager import ProcessManager


def build_adapter(cfg: RuntimeConfig, pm: ProcessManager) -> InferenceAdapter:
    name = (cfg.adapter or "fixture").lower().strip()
    if name == "fixture":
        return FixtureAdapter(cfg, pm)
    if name == "ollama":
        return OllamaAdapter(cfg, pm)
    if name in {"llamacpp", "llama.cpp", "llama_server", "llama-server"}:
        return LlamaCppAdapter(cfg, pm)
    raise ValueError(f"unknown_adapter:{name}")
