"""llama.cpp adapter via official ``llama-server`` OpenAI-compatible HTTP API.

Binary allowlisted as ``llama-server``; args restricted by ProcessManager.
GPU layers via ``-ngl`` when configured. Model path must be a local file —
never taken from remote model-metadata shell fields.
"""

from __future__ import annotations

import socket
from pathlib import Path
from typing import Any, AsyncIterator

from ai_hub_llm.contracts import ModelCapabilities
from ai_hub_llm.inference.provider import GenerateRequest, GenerateResult, HealthStatus

from ai_hub_local_runtime.adapters.base import AdapterStatus, InferenceAdapter
from ai_hub_local_runtime.adapters.openai_compat import OpenAICompatClient
from ai_hub_local_runtime.config import RuntimeConfig
from ai_hub_local_runtime.process_manager import ProcessManager, find_listening_pids


def _port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


class LlamaCppAdapter(InferenceAdapter):
    name = "llamacpp"

    def __init__(self, cfg: RuntimeConfig, pm: ProcessManager) -> None:
        self.cfg = cfg
        self.pm = pm
        self._host = cfg.llama_host
        self._port = cfg.llama_port
        self._model_path = (cfg.llama_model_path or "").strip()
        # Honest defaults for stock llama-server: streaming yes; tools need --jinja
        # and model template — do not claim tools/structured until enabled explicitly.
        self._caps = ModelCapabilities(
            tools=False,
            streaming=True,
            vision=False,
            structured_output=False,
            reasoning=False,
            privacy_local=True,
            context_window=cfg.llama_ctx,
            max_output_tokens=min(cfg.llama_ctx, 8192),
        )
        self._client = OpenAICompatClient(
            base_url=f"http://{self._host}:{self._port}",
            provider_id=self.name,
            capabilities=self._caps,
        )
        self._loaded: set[str] = set()
        self._started_by_us = False

    def capabilities(self) -> ModelCapabilities:
        return self._caps

    async def start(self) -> None:
        if _port_open(self._host, self._port):
            h = await self.health()
            if h.ok:
                return
            raise RuntimeError(f"llama_port_busy_unhealthy:{self._port}")
        if not self._model_path:
            raise RuntimeError("llama_model_path_required")
        path = Path(self._model_path)
        if not path.is_file():
            raise RuntimeError(f"llama_model_missing:{path}")
        args = [
            "-m",
            str(path.resolve()),
            "--host",
            self._host,
            "--port",
            str(self._port),
            "-c",
            str(self.cfg.llama_ctx),
            "-ngl",
            str(max(0, self.cfg.llama_n_gpu_layers)),
        ]
        self.pm.spawn(
            "llama_server",
            self.cfg.llama_server_bin,
            args,
            start_timeout_sec=self.cfg.start_timeout_sec,
            ready_check=lambda: _port_open(self._host, self._port),
        )
        self._started_by_us = True
        self._loaded.add(path.stem)

    async def stop(self) -> None:
        if self._started_by_us:
            self.pm.terminate("llama_server", reason="adapter_stop")
            self._started_by_us = False

    async def health(self) -> HealthStatus:
        return await self._client.health()

    async def status(self) -> AdapterStatus:
        h = await self.health()
        return AdapterStatus(
            name=self.name,
            ready=h.ok,
            detail=h.detail,
            models=list(self._loaded) or h.model_refs_loaded,
            resources={
                "port": self._port,
                "pids": find_listening_pids(self._port),
                "n_gpu_layers": self.cfg.llama_n_gpu_layers,
                "started_by_runtime": self._started_by_us,
                "model_path": self._model_path or None,
            },
        )

    async def list_models(self) -> list[dict[str, Any]]:
        try:
            return await self._client.list_models()
        except Exception:
            if self._loaded:
                return [{"id": m, "object": "model", "owned_by": "llamacpp"} for m in self._loaded]
            return []

    async def load_model(self, model_ref: str) -> None:
        # llama-server loads one GGUF at process start; switching requires restart.
        if self._model_path and Path(self._model_path).stem == model_ref:
            self._loaded.add(model_ref)
            return
        if model_ref == self._model_path or model_ref == str(Path(self._model_path).resolve()):
            self._loaded.add(Path(self._model_path).stem)
            return
        raise RuntimeError(
            "llamacpp_single_model_process; restart runtime with AIHUB_LR_LLAMA_MODEL set"
        )

    async def unload_model(self, model_ref: str) -> None:
        self._loaded.discard(model_ref)
        # Full unload = stop server (isolates memory); does not stop Runtime process.
        await self.stop()

    async def generate(self, request: GenerateRequest) -> GenerateResult:
        return await self._client.generate(request)

    async def stream(self, request: GenerateRequest) -> AsyncIterator[str]:
        async for chunk in self._client.stream(request):
            yield chunk

    async def cancel(self, request_id: str) -> bool:
        return await self._client.cancel(request_id)
