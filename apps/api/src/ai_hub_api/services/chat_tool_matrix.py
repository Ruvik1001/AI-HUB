"""Tool-spec selection by mode/channel/bridge — pure filtering over full catalog."""

from __future__ import annotations

from typing import Any

from ai_hub_agents.phase_plan import filter_tool_specs

# Named allowlists — single place for Ask/Agent/VS Code policy (not duplicated in clients).
FAST_NAMES = frozenset({"web_fetch", "http_request", "hub_file_read", "memory_save"})
DOC_NAMES = frozenset(
    {"web_fetch", "http_request", "hub_file_read", "hub_file_write", "doc_create"}
)
RESEARCH_NAMES = frozenset({"web_fetch", "http_request", "hub_file_read"})
VSCODE_BASE = frozenset(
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
        "local_exec",
        "local_ops_catalog",
        "local_grep",
        "local_glob",
        "local_tree",
        "local_apply_patch",
        "device_deliver",
        "telegram_send",
    }
)
VSCODE_ASK = frozenset(
    {
        "web_fetch",
        "http_request",
        "hub_file_read",
        "memory_save",
        "skills_list",
        "skills_apply",
        "local_read",
        "local_list",
        "local_grep",
        "local_glob",
        "local_tree",
        "telegram_send",
    }
)
BRIDGE_READ = frozenset(
    {"local_read", "local_list", "local_grep", "local_glob", "local_tree", "device_deliver"}
)
BRIDGE_WRITE = frozenset(
    {"local_write", "local_run", "local_exec", "local_ops_catalog", "local_apply_patch"}
)


def _tool_names(tools: list[dict[str, Any]]) -> set[str]:
    out: set[str] = set()
    for t in tools or []:
        if not isinstance(t, dict):
            continue
        name = str(((t.get("function") or {}).get("name")) or "")
        if name:
            out.add(name)
    return out


def select_tools_for_turn(
    tools_full: list[dict[str, Any]],
    *,
    mode: str,
    channel: str,
    operator_on: bool,
    is_deck: bool,
    is_doc: bool,
    tier: str | None,
    depth_tier: str,
    orchestrate: bool,
    bridge_online: bool,
) -> list[dict[str, Any]]:
    """Pick OpenAI tool specs for this turn. Does not mutate ``tools_full``."""
    tools_fast = filter_tool_specs(tools_full, FAST_NAMES)
    tools_doc = filter_tool_specs(tools_full, DOC_NAMES)
    tools_vscode = filter_tool_specs(tools_full, VSCODE_BASE)

    is_vscode = (channel or "").lower() == "vscode"
    if is_deck:
        tools = list(tools_full)
    elif is_doc:
        tools = tools_doc
    elif is_vscode:
        if operator_on or mode in {"agent", "debug", "multitask"}:
            tools = list(tools_full) if operator_on else tools_vscode
        elif mode == "ask":
            tools = filter_tool_specs(tools_full, VSCODE_ASK)
        else:
            tools = tools_vscode
    elif (tier or depth_tier) in {"nano", "cheap"} and not orchestrate:
        tools = tools_fast
    else:
        tools = list(tools_full)

    # Any channel: if VS Code bridge is online, expose local_* so TG/Web can inspect the PC repo.
    if bridge_online and not operator_on:
        local_names = set(BRIDGE_READ)
        if mode in {"agent", "debug", "multitask", "plan"}:
            local_names |= BRIDGE_WRITE
        have = _tool_names(tools)
        if not local_names.issubset(have):
            tools = filter_tool_specs(tools_full, have | local_names) or tools

    return tools
