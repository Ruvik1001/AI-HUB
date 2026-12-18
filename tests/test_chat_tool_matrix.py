"""Characterization: tool matrix for Ask/Agent/VS Code / bridge."""

from __future__ import annotations

from ai_hub_api.services.chat_tool_matrix import (
    DOC_NAMES,
    VSCODE_ASK,
    select_tools_for_turn,
)


def _spec(name: str) -> dict:
    return {"type": "function", "function": {"name": name}}


def _full() -> list[dict]:
    names = sorted(
        set(DOC_NAMES)
        | set(VSCODE_ASK)
        | {
            "local_write",
            "local_run",
            "local_apply_patch",
            "device_deliver",
            "telegram_send",
            "skills_list",
            "skills_apply",
            "ssh_run",
            "doc_create",
            "hub_file_write",
        }
    )
    return [_spec(n) for n in names]


def _names(tools: list[dict]) -> set[str]:
    return {t["function"]["name"] for t in tools}


def test_ask_vscode_is_readonly_local():
    tools = select_tools_for_turn(
        _full(),
        mode="ask",
        channel="vscode",
        operator_on=False,
        is_deck=False,
        is_doc=False,
        tier="standard",
        depth_tier="standard",
        orchestrate=False,
        bridge_online=False,
    )
    n = _names(tools)
    assert "local_read" in n
    assert "local_write" not in n
    assert "local_run" not in n


def test_agent_vscode_gets_writes():
    tools = select_tools_for_turn(
        _full(),
        mode="agent",
        channel="vscode",
        operator_on=False,
        is_deck=False,
        is_doc=False,
        tier="standard",
        depth_tier="standard",
        orchestrate=False,
        bridge_online=False,
    )
    n = _names(tools)
    assert "local_write" in n
    assert "local_apply_patch" in n


def test_doc_path_limits_to_doc_tools():
    tools = select_tools_for_turn(
        _full(),
        mode="ask",
        channel="web",
        operator_on=False,
        is_deck=False,
        is_doc=True,
        tier="standard",
        depth_tier="standard",
        orchestrate=False,
        bridge_online=False,
    )
    assert _names(tools) == set(DOC_NAMES) & _names(_full())


def test_bridge_online_adds_local_read_on_cheap_path():
    # nano/cheap + no orch → tools_fast (no local_*); bridge then injects read-only locals
    tools = select_tools_for_turn(
        _full(),
        mode="ask",
        channel="web",
        operator_on=False,
        is_deck=False,
        is_doc=False,
        tier="nano",
        depth_tier="nano",
        orchestrate=False,
        bridge_online=True,
    )
    n = _names(tools)
    assert "local_read" in n
    assert "device_deliver" in n
    assert "local_write" not in n  # ask + bridge inject → read only


def test_bridge_agent_gets_write_locals():
    tools = select_tools_for_turn(
        _full(),
        mode="agent",
        channel="telegram",
        operator_on=False,
        is_deck=False,
        is_doc=False,
        tier="standard",
        depth_tier="standard",
        orchestrate=False,
        bridge_online=True,
    )
    n = _names(tools)
    assert "local_write" in n
    assert "local_run" in n


def test_operator_vscode_gets_full_catalog():
    tools = select_tools_for_turn(
        _full(),
        mode="ask",
        channel="vscode",
        operator_on=True,
        is_deck=False,
        is_doc=False,
        tier="nano",
        depth_tier="nano",
        orchestrate=False,
        bridge_online=False,
    )
    assert _names(tools) == _names(_full())
