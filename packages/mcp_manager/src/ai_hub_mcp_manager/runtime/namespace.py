"""Prevent MCP tools from colliding with / substituting native hub tools."""

from __future__ import annotations

from typing import Any

# Bare function names reserved by the hub (must never appear without mcp. prefix).
RESERVED_NATIVE_TOOL_NAMES = frozenset(
    {
        "web_fetch",
        "http_request",
        "hub_file_read",
        "hub_file_write",
        "doc_create",
        "memory_save",
        "skills_list",
        "skills_apply",
        "local_read",
        "local_write",
        "local_list",
        "local_run",
        "local_grep",
        "local_glob",
        "local_tree",
        "local_apply_patch",
        "device_deliver",
        "telegram_send",
    }
)


def is_reserved_native_name(name: str) -> bool:
    return (name or "").strip().lower() in RESERVED_NATIVE_TOOL_NAMES


def assert_mcp_tool_id_safe(tool_id: str) -> None:
    """Raise ValueError if tool_id is not namespaced or equals a native name."""
    tid = (tool_id or "").strip()
    if not tid.startswith("mcp."):
        raise ValueError("tool_name_collision")
    if is_reserved_native_name(tid):
        raise ValueError("tool_name_collision")
    # Bare segment after last dot must not be used as OpenAI name without prefix —
    # we always expose full mcp.* id, so reserved check is on full id and on mistaken bare.
    parts = tid.split(".")
    if len(parts) >= 3 and is_reserved_native_name(parts[-1]) and parts[0] != "mcp":
        raise ValueError("tool_name_collision")


def filter_colliding_specs(
    specs: list[Any],
    *,
    native_names: frozenset[str] | None = None,
) -> tuple[list[Any], list[dict[str, str]]]:
    """Drop specs that would collide; return (kept, collisions for diagnostics)."""
    reserved = native_names or RESERVED_NATIVE_TOOL_NAMES
    kept: list[Any] = []
    collisions: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for spec in specs:
        tid = getattr(spec, "id", None) or ""
        if tid in seen_ids:
            collisions.append({"tool_id": tid, "reason": "duplicate_mcp_id"})
            continue
        if not str(tid).startswith("mcp."):
            collisions.append({"tool_id": str(tid), "reason": "missing_mcp_namespace"})
            continue
        if str(tid) in reserved or is_reserved_native_name(str(tid)):
            collisions.append({"tool_id": str(tid), "reason": "native_name_collision"})
            continue
        seen_ids.add(str(tid))
        kept.append(spec)
    return kept, collisions


def estimate_schema_tokens(schema: dict[str, Any] | None) -> int:
    """Rough token estimate (~4 chars/token) for context budget."""
    import json

    raw = json.dumps(schema or {}, default=str)
    return max(1, len(raw) // 4)
