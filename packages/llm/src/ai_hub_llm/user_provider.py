"""OpenAI-compatible completion against a user-owned provider."""

from __future__ import annotations

import os
from typing import Any

import httpx

from ai_hub_llm.safety import validate_provider_base_url


class UserProviderError(ValueError):
    """User provider cannot be used for this request."""


def _chat_url(base_url: str) -> str:
    root = base_url.rstrip("/")
    if root.endswith("/chat/completions"):
        return root
    if root.endswith("/v1"):
        return f"{root}/chat/completions"
    return f"{root}/v1/chat/completions"


async def complete_openai_compatible(
    *,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, Any]],
    allow_lan: bool,
    timeout: float = 60.0,
) -> dict[str, Any]:
    ok, err = validate_provider_base_url(
        base_url,
        allow_http_local=allow_lan,
        allow_loopback=allow_lan,
        allow_lan=allow_lan,
    )
    if not ok:
        raise UserProviderError(err or "invalid_base_url")
    if os.getenv("LLM_MOCK", "0") == "1":
        last = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                last = str(msg.get("content") or "")
                break
        return {
            "content": f"[mock user-provider] {last[:400]}",
            "model": model or "user-mock",
            "prompt_tokens": max(1, len(last) // 4),
            "completion_tokens": 8,
            "mocked": True,
        }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = {
        "model": model or "default",
        "messages": messages,
        "temperature": 0.2,
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        res = await client.post(_chat_url(base_url), headers=headers, json=payload)
    if res.status_code >= 400:
        raise UserProviderError(f"provider_http_{res.status_code}")
    data = res.json()
    choices = data.get("choices") or []
    content = ""
    if choices:
        content = str((choices[0].get("message") or {}).get("content") or "")
    usage = data.get("usage") or {}
    return {
        "content": content,
        "model": str(data.get("model") or model),
        "prompt_tokens": int(usage.get("prompt_tokens") or 0),
        "completion_tokens": int(usage.get("completion_tokens") or 0),
        "mocked": False,
    }
