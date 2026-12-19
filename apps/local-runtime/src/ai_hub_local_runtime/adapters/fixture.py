"""Fixture adapter — manages the official fixture_engine subprocess."""

from __future__ import annotations

import socket
import sys
from typing import Any, AsyncIterator

import httpx
from ai_hub_llm.contracts import ModelCapabilities
from ai_hub_llm.inference.provider import GenerateRequest, GenerateResult, HealthStatus

from ai_hub_local_runtime.adapters.base import AdapterStatus, InferenceAdapter
from ai_hub_local_runtime.adapters.openai_compat import OpenAICompatClient
from ai_hub_local_runtime.config import RuntimeConfig
from ai_hub_local_runtime.fixture_engine import FIXTURE_MODEL
from ai_hub_local_runtime.process_manager import ProcessManager, find_listening_pids


def _port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


class FixtureAdapter(InferenceAdapter):
    name = "fixture"

    def __init__(self, cfg: RuntimeConfig, pm: ProcessManager) -> None:
        self.cfg = cfg
        self.pm = pm
        self._port = _pick_port()
        self._host = "127.0.0.1"
        self._caps = ModelCapabilities(
            tools=False,
            streaming=True,
            vision=False,
            structured_output=False,
            reasoning=False,
            privacy_local=True,
            context_window=2048,
            max_output_tokens=512,
        )
        self._client = OpenAICompatClient(
            base_url=f"http://{self._host}:{self._port}",
            provider_id="fixture",
            capabilities=self._caps,
        )
        self._loaded: set[str] = {FIXTURE_MODEL}

    def capabilities(self) -> ModelCapabilities:
        return self._caps

    async def start(self) -> None:
        if _port_open(self._host, self._port):
            # Reuse existing fixture listener only if it answers our health
            async with httpx.AsyncClient(timeout=2.0, trust_env=False) as client:
                try:
                    r = await client.get(f"http://{self._host}:{self._port}/health")
                    if r.status_code == 200 and (r.json() or {}).get("engine") == "fixture":
                        return
                except Exception as exc:
                    raise RuntimeError(f"port_busy_not_fixture:{self._port}:{exc}") from exc
            raise RuntimeError(f"port_busy:{self._port}")
        exe = sys.executable
        args = [
            "-m",
            "ai_hub_local_runtime.fixture_engine",
            "--host",
            self._host,
            "--port",
            str(self._port),
        ]
        self.pm.spawn(
            "fixture_engine",
            exe,
            args,
            start_timeout_sec=self.cfg.start_timeout_sec,
            ready_check=lambda: _port_open(self._host, self._port),
        )

    async def stop(self) -> None:
        self.pm.terminate("fixture_engine", reason="adapter_stop")

    async def health(self) -> HealthStatus:
        return await self._client.health()

    async def status(self) -> AdapterStatus:
        h = await self.health()
        return AdapterStatus(
            name=self.name,
            ready=h.ok,
            detail=h.detail,
            models=list(self._loaded),
            resources={"port": self._port, "pids": find_listening_pids(self._port)},
        )

    async def list_models(self) -> list[dict[str, Any]]:
        return await self._client.list_models()

    async def load_model(self, model_ref: str) -> None:
        if model_ref not in {FIXTURE_MODEL, "fixture-tiny", "catalog/fixture-tiny"}:
            raise RuntimeError(f"unknown_fixture_model:{model_ref}")
        self._loaded.add(FIXTURE_MODEL if model_ref == "catalog/fixture-tiny" else model_ref)

    async def unload_model(self, model_ref: str) -> None:
        self._loaded.discard(model_ref)

    async def generate(self, request: GenerateRequest) -> GenerateResult:
        if request.model_ref is None:
            request.model_ref = FIXTURE_MODEL
        return await self._client.generate(request)

    async def stream(self, request: GenerateRequest) -> AsyncIterator[str]:
        if request.model_ref is None:
            request.model_ref = FIXTURE_MODEL
        async for chunk in self._client.stream(request):
            yield chunk

    async def cancel(self, request_id: str) -> bool:
        return await self._client.cancel(request_id)


def _pick_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
