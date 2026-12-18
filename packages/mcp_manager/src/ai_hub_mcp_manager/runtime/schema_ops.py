"""Tool argument schema validation + output sanitization / redaction."""

from __future__ import annotations

import json
import re
from typing import Any

from ai_hub_mcp_manager.errors import McpRuntimeError

_SECRET_KEY_RE = re.compile(
    r"(token|secret|password|passwd|authorization|api[_-]?key|credential)",
    re.I,
)
_SECRET_VALUE_RE = re.compile(
    r"(?i)(bearer\s+[a-z0-9._\-]+|sk-[a-z0-9]{16,}|ghp_[a-z0-9]{20,})"
)


def validate_tool_arguments(
    arguments: dict[str, Any] | None,
    input_schema: dict[str, Any] | None,
) -> dict[str, Any]:
    """Lightweight JSON-Schema-ish checks (required + type for top-level props)."""
    args = dict(arguments or {})
    schema = input_schema or {}
    if schema.get("type") and schema.get("type") != "object":
        # Only object tool args supported at hub boundary
        raise McpRuntimeError(
            "mcp_schema_invalid",
            "tool input schema must be type=object",
            retryable=False,
        )
    required = schema.get("required") if isinstance(schema.get("required"), list) else []
    missing = [r for r in required if r not in args]
    if missing:
        raise McpRuntimeError(
            "mcp_schema_invalid",
            f"missing required arguments: {', '.join(str(m) for m in missing[:8])}",
            retryable=False,
            details={"missing": missing[:16]},
        )
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    for key, prop in props.items():
        if key not in args or not isinstance(prop, dict):
            continue
        expected = prop.get("type")
        if not expected:
            continue
        val = args[key]
        if val is None and prop.get("nullable"):
            continue
        if not _type_ok(val, expected):
            raise McpRuntimeError(
                "mcp_schema_invalid",
                f"argument {key!r} has wrong type (expected {expected})",
                retryable=False,
                details={"argument": key, "expected": expected},
            )
    return args


def _type_ok(val: Any, expected: str | list) -> bool:
    if isinstance(expected, list):
        return any(_type_ok(val, e) for e in expected)
    return {
        "string": isinstance(val, str),
        "number": isinstance(val, (int, float)) and not isinstance(val, bool),
        "integer": isinstance(val, int) and not isinstance(val, bool),
        "boolean": isinstance(val, bool),
        "object": isinstance(val, dict),
        "array": isinstance(val, list),
        "null": val is None,
    }.get(str(expected), True)


def sanitize_tool_output(payload: dict[str, Any], *, max_bytes: int) -> dict[str, Any]:
    """Redact secret-looking fields and bound payload size."""
    out = _redact_obj(payload)
    raw = json.dumps(out, default=str)
    if len(raw.encode("utf-8")) <= max_bytes:
        return out
    # Prefer truncating content blocks
    content = out.get("content")
    if isinstance(content, list) and content:
        block = dict(content[0]) if isinstance(content[0], dict) else {"type": "text", "text": str(content[0])}
        text = str(block.get("text") or "")
        budget = max(64, max_bytes // 2)
        block["text"] = text[:budget] + "…[truncated]"
        out["content"] = [block]
    out["structured_content"] = None
    out["truncated"] = True
    out["truncate_reason"] = "tool_response_bytes"
    # Final hard cap
    raw2 = json.dumps(out, default=str)
    if len(raw2.encode("utf-8")) > max_bytes:
        out = {
            "ok": out.get("ok"),
            "status": out.get("status") or "error",
            "tool": out.get("tool"),
            "truncated": True,
            "truncate_reason": "tool_response_bytes",
            "content": [{"type": "text", "text": "[output omitted: exceeded size limit]"}],
            "error": "mcp_output_oversized",
        }
    return out


def _redact_obj(obj: Any) -> Any:
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            if _SECRET_KEY_RE.search(str(k)):
                out[k] = "[redacted]"
            else:
                out[k] = _redact_obj(v)
        return out
    if isinstance(obj, list):
        return [_redact_obj(x) for x in obj[:200]]
    if isinstance(obj, str):
        return _SECRET_VALUE_RE.sub("[redacted]", obj)
    return obj
