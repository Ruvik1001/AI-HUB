"""Shared OpenAI-compatible client used by llama.cpp and fixture adapters."""

from __future__ import annotations

import json
from typing import Any, AsyncIterator

import httpx

from ai_hub_llm.contracts import ModelCapabilities
from ai_hub_llm.inference.provider import ChatMessage, GenerateRequest, GenerateResult, HealthStatus


class OpenAICompatClient:
    def __init__(
        self,
        *,
        base_url: str,
        provider_id: str,
        capabilities: ModelCapabilities,
        timeout: float = 60.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.provider_id = provider_id
        self._capabilities = capabilities
        self._timeout = timeout
        self._cancel: set[str] = set()

    def capabilities(self) -> ModelCapabilities:
        return self._capabilities

    async def health(self) -> HealthStatus:
        try:
            async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
                for path in ("/health", "/v1/models"):
                    try:
                        r = await client.get(f"{self.base_url}{path}")
                        if r.status_code < 500:
                            models: list[str] = []
                            if path == "/v1/models" and r.status_code == 200:
                                data = r.json()
                                models = [
                                    m.get("id", "") for m in (data.get("data") or []) if m.get("id")
                                ]
                            return HealthStatus(
                                ok=True,
                                provider_id=self.provider_id,
                                detail="ok",
                                model_refs_loaded=models,
                            )
                    except httpx.HTTPError:
                        continue
            return HealthStatus(ok=False, provider_id=self.provider_id, detail="unreachable")
        except Exception as exc:  # noqa: BLE001 — health must not raise into Runtime
            return HealthStatus(ok=False, provider_id=self.provider_id, detail=str(exc)[:200])

    async def list_models(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=self._timeout, trust_env=False) as client:
            r = await client.get(f"{self.base_url}/v1/models")
            r.raise_for_status()
            data = r.json()
            return list(data.get("data") or [])

    async def generate(self, request: GenerateRequest) -> GenerateResult:
        if request.tools and not self._capabilities.tools:
            raise RuntimeError("tools_not_supported")
        if request.response_format and not self._capabilities.structured_output:
            raise RuntimeError("structured_output_not_supported")
        body: dict[str, Any] = {
            "model": request.model_ref or "default",
            "messages": [m.to_dict() if isinstance(m, ChatMessage) else m for m in request.messages],
            "stream": False,
        }
        if request.max_tokens is not None:
            body["max_tokens"] = request.max_tokens
        if request.temperature is not None:
            body["temperature"] = request.temperature
        if request.tools and self._capabilities.tools:
            body["tools"] = request.tools
        if request.response_format and self._capabilities.structured_output:
            body["response_format"] = request.response_format
        async with httpx.AsyncClient(timeout=self._timeout, trust_env=False) as client:
            r = await client.post(f"{self.base_url}/v1/chat/completions", json=body)
            if r.status_code >= 400:
                raise RuntimeError(f"engine_http_{r.status_code}:{r.text[:300]}")
            data = r.json()
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        return GenerateResult(
            content=str(msg.get("content") or ""),
            model_ref=str(data.get("model") or request.model_ref or ""),
            provider_id=self.provider_id,
            finish_reason=choice.get("finish_reason"),
            tool_calls=list(msg.get("tool_calls") or []),
            usage=dict(data.get("usage") or {}),
            mocked=False,
        )

    async def stream(self, request: GenerateRequest) -> AsyncIterator[str]:
        if not self._capabilities.streaming:
            raise RuntimeError("streaming_not_supported")
        body: dict[str, Any] = {
            "model": request.model_ref or "default",
            "messages": [m.to_dict() if isinstance(m, ChatMessage) else m for m in request.messages],
            "stream": True,
        }
        async with httpx.AsyncClient(timeout=self._timeout, trust_env=False) as client:
            async with client.stream("POST", f"{self.base_url}/v1/chat/completions", json=body) as r:
                if r.status_code >= 400:
                    text = (await r.aread()).decode("utf-8", errors="replace")[:300]
                    raise RuntimeError(f"engine_http_{r.status_code}:{text}")
                async for line in r.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    try:
                        chunk = json.loads(payload)
                    except json.JSONDecodeError:
                        continue
                    delta = ((chunk.get("choices") or [{}])[0].get("delta") or {})
                    content = delta.get("content")
                    if content:
                        yield str(content)

    async def cancel(self, request_id: str) -> bool:
        self._cancel.add(request_id)
        return True
