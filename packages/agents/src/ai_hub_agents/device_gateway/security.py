"""Minimize payload; strip secrets; forbid device-side tool/shell from model alone."""

from __future__ import annotations

from typing import Any

from ai_hub_agents.device_gateway.types import ResourcePolicy

SECRET_KEYS = frozenset(
    {
        "api_key",
        "access_token",
        "refresh_token",
        "authorization",
        "password",
        "secret",
        "token",
        "private_key",
        "credentials",
        "bearer",
    }
)


def sanitize_inference_payload(
    payload: dict[str, Any],
    *,
    policy: ResourcePolicy,
) -> dict[str, Any]:
    """
    Send only the minimum needed for local inference.
    Never include Hub cloud provider keys. Tools/shell must NOT run on device
    from model output alone — Hub authorization owns tool execution.
    """
    out: dict[str, Any] = {
        "schema_version": 1,
        "kind": "device.inference.chat",
        "messages": _strip_message_secrets(list(payload.get("messages") or [])),
        "model_hint": payload.get("model_hint") or payload.get("model"),
        "max_tokens": payload.get("max_tokens"),
        "temperature": payload.get("temperature"),
        "task_type": payload.get("task_type"),
        "project_id": payload.get("project_id"),
        "required_capabilities": list(payload.get("required_capabilities") or []),
        # Explicit: device must not execute tools from this lease
        "tools_forbidden": True,
        "shell_forbidden": True,
    }
    if policy.allow_secrets_in_payload:
        # Still never pass cloud API keys
        for k in ("context_note",):
            if k in payload:
                out[k] = payload[k]
    if policy.allow_private_files and payload.get("file_refs"):
        out["file_refs"] = list(payload["file_refs"])
    # Drop anything that looks like a tool call plan for local execution
    out.pop("tools", None)
    out.pop("tool_choice", None)
    out.pop("functions", None)
    return {k: v for k, v in out.items() if v is not None}


def _strip_message_secrets(messages: list[Any]) -> list[dict[str, Any]]:
    clean: list[dict[str, Any]] = []
    for m in messages:
        if not isinstance(m, dict):
            continue
        role = str(m.get("role") or "user")
        content = m.get("content")
        if isinstance(content, str):
            # Soft redact obvious key patterns without importing full prompt into logs
            text = content
            for marker in ("sk-", "Bearer ", "ghp_", "gho_", "xoxb-"):
                if marker in text:
                    text = text.replace(marker, "[redacted]")
            clean.append({"role": role, "content": text})
        elif content is None:
            clean.append({"role": role, "content": ""})
        else:
            clean.append({"role": role, "content": str(content)[:50_000]})
    return clean


def validate_result_shape(result: dict[str, Any]) -> tuple[bool, str]:
    if not isinstance(result, dict):
        return False, "result_not_object"
    if "content" not in result and "error" not in result:
        return False, "missing_content_or_error"
    # Device must not claim it ran tools
    if result.get("tools_executed") or result.get("shell_executed"):
        return False, "device_must_not_execute_tools"
    return True, "ok"


def deep_strip_secrets(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: ("[redacted]" if str(k).lower() in SECRET_KEYS else deep_strip_secrets(v))
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [deep_strip_secrets(x) for x in obj]
    return obj
