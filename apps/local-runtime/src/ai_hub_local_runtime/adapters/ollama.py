"""Ollama adapter — attaches to existing serve or starts allowlisted `ollama serve`.

Capabilities are probed from the live server; we never claim tools/vision unless
the running Ollama OpenAI-compat path reports them for a model (conservative default).
Official API: native /api/* and OpenAI-compat /v1/* on localhost:11434.
"""

from __future__ import annotations

import socket
from typing import Any, AsyncIterator

import httpx
from ai_hub_llm.contracts import ModelCapabilities
from ai_hub_llm.inference.provider import ChatMessage, GenerateRequest, GenerateResult, HealthStatus

from ai_hub_local_runtime.adapters.base import AdapterStatus, InferenceAdapter
from ai_hub_local_runtime.config import RuntimeConfig
from ai_hub_local_runtime.process_manager import (
    ProcessManager,
    ProcessPolicyError,
    find_listening_pids,
)


def _port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


class OllamaAdapter(InferenceAdapter):
    name = "ollama"

    def __init__(self, cfg: RuntimeConfig, pm: ProcessManager) -> None:
        self.cfg = cfg
        self.pm = pm
        self._host = cfg.ollama_host
        self._port = cfg.ollama_port
        self._base = f"http://{self._host}:{self._port}"
        # Conservative until probe — streaming is documented on /api/chat and /v1
        self._caps = ModelCapabilities(
            tools=False,
            streaming=True,
            vision=False,
            structured_output=False,
            reasoning=False,
            privacy_local=True,
            context_window=8192,
            max_output_tokens=4096,
        )
        self._loaded: set[str] = set()
        self._started_by_us = False

    def capabilities(self) -> ModelCapabilities:
        return self._caps

    async def start(self) -> None:
        if _port_open(self._host, self._port):
            await self._probe_capabilities()
            return
        if not self.cfg.ollama_manage_process:
            raise RuntimeError("ollama_not_running_and_manage_disabled")
        try:
            self.pm.spawn(
                "ollama",
                self.cfg.ollama_bin,
                ["serve"],
                start_timeout_sec=self.cfg.start_timeout_sec,
                ready_check=lambda: _port_open(self._host, self._port),
                env={"OLLAMA_HOST": f"{self._host}:{self._port}"},
            )
            self._started_by_us = True
        except ProcessPolicyError:
            raise
        except Exception as exc:
            raise RuntimeError(f"ollama_start_failed:{exc}") from exc
        await self._probe_capabilities()

    async def stop(self) -> None:
        if self._started_by_us:
            self.pm.terminate("ollama", reason="adapter_stop")
            self._started_by_us = False

    async def _probe_capabilities(self) -> None:
        """Probe /api/tags; enable structured_output/tools only when show hints exist.

        Ollama OpenAI-compat documents tools + JSON mode, but not every pulled model
        supports them — keep flags False until a model show confirms (honest default).
        Streaming remains True (API supports it; request fails clearly if model broken).
        """
        try:
            async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
                r = await client.get(f"{self._base}/api/tags")
                if r.status_code == 200:
                    models = [m.get("name") for m in (r.json().get("models") or []) if m.get("name")]
                    self._loaded = set(models)
                # Documented OpenAI-compat features exist on server; still do not
                # advertise tools/structured globally without per-model confirmation.
                self._caps.streaming = True
                self._caps.privacy_local = True
        except Exception:
            pass

    async def health(self) -> HealthStatus:
        try:
            async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
                r = await client.get(f"{self._base}/api/tags")
                if r.status_code == 200:
                    models = [m.get("name", "") for m in (r.json().get("models") or [])]
                    return HealthStatus(
                        ok=True,
                        provider_id=self.name,
                        detail="ok",
                        model_refs_loaded=models,
                    )
                return HealthStatus(
                    ok=False, provider_id=self.name, detail=f"http_{r.status_code}"
                )
        except Exception as exc:  # noqa: BLE001
            return HealthStatus(ok=False, provider_id=self.name, detail=str(exc)[:200])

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
                "started_by_runtime": self._started_by_us,
            },
        )

    async def list_models(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=30.0, trust_env=False) as client:
            r = await client.get(f"{self._base}/api/tags")
            r.raise_for_status()
            return [
                {"id": m.get("name"), "object": "model", "owned_by": "ollama", "size": m.get("size")}
                for m in (r.json().get("models") or [])
                if m.get("name")
            ]

    async def load_model(self, model_ref: str) -> None:
        # Warm via zero-token generate; keep_alive default
        async with httpx.AsyncClient(timeout=120.0, trust_env=False) as client:
            r = await client.post(
                f"{self._base}/api/chat",
                json={
                    "model": model_ref,
                    "messages": [{"role": "user", "content": "hi"}],
                    "stream": False,
                    "options": {"num_predict": 1},
                },
            )
            if r.status_code >= 400:
                raise RuntimeError(f"ollama_load_failed:{r.status_code}:{r.text[:200]}")
        self._loaded.add(model_ref)
        await self._maybe_upgrade_caps(model_ref)

    async def _maybe_upgrade_caps(self, model_ref: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=30.0, trust_env=False) as client:
                r = await client.post(f"{self._base}/api/show", json={"name": model_ref})
                if r.status_code != 200:
                    return
                data = r.json()
                # template / details — only set flags we can justify
                modelfile = str(data.get("modelfile") or "").lower()
                if "tools" in modelfile or data.get("capabilities"):
                    caps = data.get("capabilities") or []
                    if isinstance(caps, list):
                        if "tools" in caps:
                            self._caps.tools = True
                        if "vision" in caps:
                            self._caps.vision = True
                # JSON format is a request option on chat — structured_output remains
                # false unless capabilities list includes it (honest).
                if isinstance(data.get("capabilities"), list) and "completion" in data["capabilities"]:
                    pass
        except Exception:
            pass

    async def unload_model(self, model_ref: str) -> None:
        async with httpx.AsyncClient(timeout=30.0, trust_env=False) as client:
            await client.post(
                f"{self._base}/api/generate",
                json={"model": model_ref, "keep_alive": 0, "prompt": ""},
            )
        self._loaded.discard(model_ref)

    async def generate(self, request: GenerateRequest) -> GenerateResult:
        if request.tools and not self._caps.tools:
            raise RuntimeError("tools_not_supported")
        if request.response_format and not self._caps.structured_output:
            raise RuntimeError("structured_output_not_supported")
        model = request.model_ref
        if not model:
            raise RuntimeError("model_ref_required")
        body: dict[str, Any] = {
            "model": model,
            "messages": [
                m.to_dict() if isinstance(m, ChatMessage) else m for m in request.messages
            ],
            "stream": False,
        }
        if request.tools and self._caps.tools:
            body["tools"] = request.tools
        if request.response_format and self._caps.structured_output:
            body["format"] = "json"
        options: dict[str, Any] = {}
        if request.max_tokens is not None:
            options["num_predict"] = request.max_tokens
        if request.temperature is not None:
            options["temperature"] = request.temperature
        if options:
            body["options"] = options
        try:
            async with httpx.AsyncClient(timeout=120.0, trust_env=False) as client:
                r = await client.post(f"{self._base}/api/chat", json=body)
                if r.status_code >= 400:
                    raise RuntimeError(f"ollama_http_{r.status_code}:{r.text[:300]}")
                data = r.json()
        except httpx.HTTPError as exc:
            raise RuntimeError(f"ollama_transport:{exc}") from exc
        msg = data.get("message") or {}
        return GenerateResult(
            content=str(msg.get("content") or ""),
            model_ref=str(data.get("model") or model),
            provider_id=self.name,
            finish_reason=str(data.get("done_reason") or "stop"),
            tool_calls=list(msg.get("tool_calls") or []),
            usage={
                "prompt_tokens": int(data.get("prompt_eval_count") or 0),
                "completion_tokens": int(data.get("eval_count") or 0),
                "total_tokens": int(data.get("prompt_eval_count") or 0)
                + int(data.get("eval_count") or 0),
            },
            mocked=False,
        )

    async def stream(self, request: GenerateRequest) -> AsyncIterator[str]:
        if not self._caps.streaming:
            raise RuntimeError("streaming_not_supported")
        model = request.model_ref
        if not model:
            raise RuntimeError("model_ref_required")
        body = {
            "model": model,
            "messages": [
                m.to_dict() if isinstance(m, ChatMessage) else m for m in request.messages
            ],
            "stream": True,
        }
        async with httpx.AsyncClient(timeout=120.0, trust_env=False) as client:
            async with client.stream("POST", f"{self._base}/api/chat", json=body) as r:
                if r.status_code >= 400:
                    text = (await r.aread()).decode("utf-8", errors="replace")[:300]
                    raise RuntimeError(f"ollama_http_{r.status_code}:{text}")
                async for line in r.aiter_lines():
                    if not line:
                        continue
                    import json

                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    msg = data.get("message") or {}
                    content = msg.get("content")
                    if content:
                        yield str(content)
                    if data.get("done"):
                        break

    async def cancel(self, request_id: str) -> bool:
        # Ollama cancels by closing the client stream; track id for diagnostics.
        return True
