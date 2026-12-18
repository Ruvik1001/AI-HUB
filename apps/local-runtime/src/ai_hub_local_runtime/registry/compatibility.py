"""Format ↔ adapter compatibility — only claim what Runtime adapters implement."""

from __future__ import annotations

# Formats each adapter can actually load today (Stage 3/5).
ADAPTER_FORMATS: dict[str, frozenset[str]] = {
    "fixture": frozenset({"remote_api"}),  # built-in fixture-tiny, no weight files
    "ollama": frozenset({"remote_api"}),  # ollama library tags via Ollama HTTP
    "llamacpp": frozenset({"gguf"}),
}

# Alias adapter config names
ADAPTER_ALIASES: dict[str, str] = {
    "llama.cpp": "llamacpp",
    "llama_server": "llamacpp",
    "llama-server": "llamacpp",
}


def normalize_adapter(name: str) -> str:
    n = (name or "").strip().lower()
    return ADAPTER_ALIASES.get(n, n)


def formats_for_adapter(adapter: str) -> frozenset[str]:
    return ADAPTER_FORMATS.get(normalize_adapter(adapter), frozenset())


def runtimes_supporting_format(weight_format: str) -> list[str]:
    fmt = (weight_format or "").lower()
    return sorted(a for a, fmts in ADAPTER_FORMATS.items() if fmt in fmts)


def check_compatible(
    *,
    weight_format: str,
    supported_runtimes: list[str],
    active_adapter: str,
) -> tuple[bool, list[str]]:
    """Return (ok, limitations)."""
    limitations: list[str] = []
    adapter = normalize_adapter(active_adapter)
    fmt = (weight_format or "unknown").lower()
    allowed = formats_for_adapter(adapter)
    if fmt == "unknown":
        return False, ["unknown_weight_format"]
    if fmt not in allowed:
        limitations.append(f"format_{fmt}_not_supported_by_adapter_{adapter}")
        # Still ok if another listed runtime supports it (install for later switch)
        others = [r for r in supported_runtimes if fmt in formats_for_adapter(r)]
        if others:
            limitations.append(f"install_ok_for_runtimes:{','.join(others)}")
            return True, limitations
        return False, limitations
    return True, limitations


def detect_format_from_path(path: str) -> str:
    lower = path.lower()
    if lower.endswith(".gguf"):
        return "gguf"
    if lower.endswith((".ggml", ".bin")) and "ggml" in lower:
        return "ggml"
    if lower.endswith(".safetensors"):
        return "safetensors"
    if lower.endswith(".onnx"):
        return "onnx"
    return "unknown"
