"""Strip secrets, prompts, source, tokens, and raw tool output from telemetry."""

from __future__ import annotations

import re
from typing import Any

_SECRET_KEYS = re.compile(
    r"(password|secret|(?<![a-z])token(?![a-z_])|api[_-]?key|authorization|cookie|private[_-]?key|credential|bearer)",
    re.I,
)
# Explicit allowlist for numeric usage fields that contain "token" substring
_SAFE_NUMERIC_KEYS = frozenset({"tokens_in", "tokens_out", "token_count", "cost_usd"})
_BLOCKED_KEYS = frozenset(
    {
        "prompt",
        "prompt_body",
        "messages",
        "source_code",
        "code",
        "content",
        "raw_output",
        "tool_output",
        "tool_result",
        "body",
        "input_text",
        "system_prompt",
    }
)
_REDACT = "[REDACTED]"


def scrub_text(value: str, *, max_len: int = 200) -> str:
    text = value or ""
    text = re.sub(r"(?i)(bearer\s+)[a-z0-9._\-]+", r"\1[REDACTED]", text)
    text = re.sub(r"(?i)(api[_-]?key\s*[:=]\s*)\S+", r"\1[REDACTED]", text)
    text = re.sub(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", _REDACT, text, flags=re.S)
    if len(text) > max_len:
        return text[: max_len - 1] + "…"
    return text


def sanitize_attributes(attrs: dict[str, Any] | None) -> dict[str, Any]:
    """Allow only safe telemetry attributes; drop high-risk keys by default."""
    out: dict[str, Any] = {}
    for k, v in (attrs or {}).items():
        key = str(k)
        low = key.lower()
        if low in _SAFE_NUMERIC_KEYS and isinstance(v, (int, float)):
            out[key] = v
            continue
        if low in _BLOCKED_KEYS or _SECRET_KEYS.search(low):
            out[key] = _REDACT
            continue
        if isinstance(v, str):
            out[key] = scrub_text(v)
        elif isinstance(v, (int, float, bool)) or v is None:
            out[key] = v
        elif isinstance(v, (list, tuple)):
            out[key] = [scrub_text(str(x), max_len=80) if isinstance(x, str) else x for x in v[:20]]
        elif isinstance(v, dict):
            out[key] = sanitize_attributes(v)
        else:
            out[key] = scrub_text(str(v), max_len=120)
    return out
