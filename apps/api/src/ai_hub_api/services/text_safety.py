"""Shared text heuristics for chat / telegram."""
from __future__ import annotations

from ai_hub_privacy.redaction import redact_secrets


def looks_like_ops_request(text: str) -> bool:
    t = (text or "").lower()
    keys = (
        "ssh",
        "docker",
        "container",
        "контейнер",
        "сервер",
        "server",
        "systemctl",
        "journalctl",
        "kubectl",
        "на сервере",
        "по ssh",
    )
    return any(k in t for k in keys)


def redact_inline_secrets(text: str) -> str:
    return redact_secrets(text or "")
