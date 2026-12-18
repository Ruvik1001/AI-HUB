"""Characterization: session-mode CTA heuristics (Ask/Plan/Agent/Debug)."""

from __future__ import annotations

from ai_hub_api.services.chat_session_mode import suggest_session_mode
from ai_hub_api.services.chat import suggest_session_mode as reexported


def test_reexport_stable():
    assert reexported is suggest_session_mode


def test_ask_to_agent_on_write_intent():
    mode, reason = suggest_session_mode("почини баг в auth.py", current="ask")
    assert mode == "agent"
    assert reason and "Agent" in reason


def test_ask_to_debug():
    mode, reason = suggest_session_mode("почему падает traceback", current="ask")
    assert mode == "debug"
    assert reason


def test_plan_execute_to_agent():
    mode, _ = suggest_session_mode("выполни план", current="plan")
    assert mode == "agent"


def test_agent_to_ask_when_question_no_writes():
    mode, reason = suggest_session_mode("what is FastAPI", current="agent", tool_trace=[])
    assert mode == "ask"
    assert reason


def test_agent_stays_when_had_writes():
    mode, reason = suggest_session_mode(
        "what is FastAPI",
        current="agent",
        tool_trace=[{"tool": "local_write", "ok": True}],
    )
    assert mode is None
    assert reason is None


def test_same_mode_returns_none():
    mode, reason = suggest_session_mode("implement feature", current="agent")
    assert mode is None
    assert reason is None
