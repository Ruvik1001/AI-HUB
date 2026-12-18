"""telegram_send tool + continuum message order tie-break."""

from __future__ import annotations

from ai_hub_agents.ssh_tool import execute_tool_call
from ai_hub_agents.telegram_notify import telegram_send


def test_telegram_send_requires_link():
    out = telegram_send(text="hi", telegram_user_id=None)
    assert out["ok"] is False
    assert out["error"] == "telegram_not_linked"


def test_telegram_send_empty():
    out = telegram_send(text="  ", telegram_user_id="1")
    assert out["ok"] is False
    assert out["error"] == "empty_text"


def test_telegram_send_via_execute_tool(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    out = execute_tool_call(
        "telegram_send",
        {"text": "hello", "_telegram_user_id": "1243274416"},
        user_id="u",
        hub_id="h",
        role="owner",
    )
    assert out["ok"] is False
    assert out["error"] == "TELEGRAM_BOT_TOKEN missing on API"


def test_msg_order_tiebreak_helpers():
    from ai_hub_channels.continuum import ConversationService

    assert ConversationService._msg_order_desc() is not None
