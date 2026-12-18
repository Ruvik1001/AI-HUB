"""Runtime configuration — loopback by default, no public bind."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass
class RuntimeConfig:
    host: str = "127.0.0.1"
    port: int = 8741
    data_dir: Path = field(default_factory=lambda: Path.home() / ".aihub" / "local-runtime")
    secret: str = ""
    allowed_origins: list[str] = field(
        default_factory=lambda: ["vscode-webview:", "vscode-file:", "null", "http://127.0.0.1"]
    )
    max_body_bytes: int = 2_000_000
    rate_limit_per_min: int = 120
    token_ttl_sec: int = 900
    adapter: str = "fixture"  # fixture | ollama | llamacpp
    ollama_bin: str = "ollama"
    ollama_host: str = "127.0.0.1"
    ollama_port: int = 11434
    ollama_manage_process: bool = True
    llama_server_bin: str = "llama-server"
    llama_host: str = "127.0.0.1"
    llama_port: int = 8742
    llama_model_path: str = ""
    llama_n_gpu_layers: int = 0
    llama_ctx: int = 4096
    start_timeout_sec: float = 45.0
    health_interval_sec: float = 5.0
    max_loaded_models: int = 2
    min_free_disk_mb: int = 512
    auto_restart_engines: bool = True
    log_level: str = "INFO"
    # Resource isolation (Stage 10)
    max_concurrent_inferences: int = 2
    max_queue_depth: int = 16
    max_child_processes: int = 4
    max_messages: int = 64
    max_message_chars: int = 100_000
    max_total_input_chars: int = 400_000
    max_context_tokens: int = 32_768
    inference_timeout_sec: float = 120.0
    max_ram_fraction: float = 0.85
    max_vram_fraction: float = 0.90

    @classmethod
    def from_env(cls) -> RuntimeConfig:
        data = Path(_env("AIHUB_LR_DATA_DIR") or str(Path.home() / ".aihub" / "local-runtime"))
        origins = [
            x.strip()
            for x in (_env("AIHUB_LR_ALLOWED_ORIGINS") or "").split(",")
            if x.strip()
        ]
        cfg = cls(
            host=_env("AIHUB_LR_HOST", "127.0.0.1"),
            port=_env_int("AIHUB_LR_PORT", 8741),
            data_dir=data,
            secret=_env("AIHUB_LR_SECRET"),
            max_body_bytes=_env_int("AIHUB_LR_MAX_BODY", 2_000_000),
            rate_limit_per_min=_env_int("AIHUB_LR_RATE_LIMIT", 120),
            token_ttl_sec=_env_int("AIHUB_LR_TOKEN_TTL", 900),
            adapter=_env("AIHUB_LR_ADAPTER", "fixture").lower(),
            ollama_bin=_env("AIHUB_LR_OLLAMA_BIN", "ollama"),
            ollama_host=_env("AIHUB_LR_OLLAMA_HOST", "127.0.0.1"),
            ollama_port=_env_int("AIHUB_LR_OLLAMA_PORT", 11434),
            ollama_manage_process=_env("AIHUB_LR_OLLAMA_MANAGE", "1") not in {"0", "false", "no"},
            llama_server_bin=_env("AIHUB_LR_LLAMA_BIN", "llama-server"),
            llama_host=_env("AIHUB_LR_LLAMA_HOST", "127.0.0.1"),
            llama_port=_env_int("AIHUB_LR_LLAMA_PORT", 8742),
            llama_model_path=_env("AIHUB_LR_LLAMA_MODEL"),
            llama_n_gpu_layers=_env_int("AIHUB_LR_LLAMA_NGL", 0),
            llama_ctx=_env_int("AIHUB_LR_LLAMA_CTX", 4096),
            start_timeout_sec=_env_float("AIHUB_LR_START_TIMEOUT", 45.0),
            health_interval_sec=_env_float("AIHUB_LR_HEALTH_INTERVAL", 5.0),
            max_loaded_models=_env_int("AIHUB_LR_MAX_LOADED", 2),
            min_free_disk_mb=_env_int("AIHUB_LR_MIN_DISK_MB", 512),
            auto_restart_engines=_env("AIHUB_LR_AUTO_RESTART", "1") not in {"0", "false", "no"},
            log_level=_env("AIHUB_LR_LOG_LEVEL", "INFO").upper(),
            max_concurrent_inferences=_env_int("AIHUB_LR_MAX_CONCURRENT", 2),
            max_queue_depth=_env_int("AIHUB_LR_MAX_QUEUE", 16),
            max_child_processes=_env_int("AIHUB_LR_MAX_CHILDREN", 4),
            max_messages=_env_int("AIHUB_LR_MAX_MESSAGES", 64),
            max_message_chars=_env_int("AIHUB_LR_MAX_MSG_CHARS", 100_000),
            max_total_input_chars=_env_int("AIHUB_LR_MAX_INPUT_CHARS", 400_000),
            max_context_tokens=_env_int("AIHUB_LR_MAX_CONTEXT", 32_768),
            inference_timeout_sec=_env_float("AIHUB_LR_INFERENCE_TIMEOUT", 120.0),
            max_ram_fraction=_env_float("AIHUB_LR_MAX_RAM_FRAC", 0.85),
            max_vram_fraction=_env_float("AIHUB_LR_MAX_VRAM_FRAC", 0.90),
        )
        if origins:
            cfg.allowed_origins = origins
        return cfg

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "logs").mkdir(exist_ok=True)
        (self.data_dir / "locks").mkdir(exist_ok=True)
        (self.data_dir / "models").mkdir(exist_ok=True)

    def validate_bind(self) -> None:
        host = (self.host or "").strip().lower()
        if host not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError(
                f"refusing non-loopback bind host={self.host!r}; "
                "set AIHUB_LR_HOST=127.0.0.1 (public ports are not allowed by default)"
            )
