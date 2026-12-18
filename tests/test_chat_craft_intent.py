"""Characterization: craft-intent keyword flags."""

from __future__ import annotations

from dataclasses import dataclass

from ai_hub_api.services.chat_craft_intent import classify_craft_intent
from ai_hub_api.services.chat_pass_merge import merge_chat_pass


def test_deck_and_quality():
    i = classify_craft_intent("сделай презентацию как у Astra, качественно")
    assert i.is_deck
    assert i.want_quality
    assert i.craft_mode("ask")


def test_doc_gost():
    i = classify_craft_intent("оформи пояснительную по ГОСТ")
    assert i.is_doc
    assert not i.is_deck


def test_code_explore_overlap():
    i = classify_craft_intent("найди в репо где docker-compose")
    assert i.is_code
    assert i.is_explore


def test_plain_chat_no_craft():
    i = classify_craft_intent("привет, как дела?")
    assert not any([i.is_deck, i.is_doc, i.is_code, i.is_explore, i.want_quality])
    assert not i.craft_mode("ask")


@dataclass
class _Pass:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    tool_trace: list | None = None
    reasoning: str | None = None
    text: str = ""


def test_merge_chat_pass_sums_usage_and_traces():
    a = _Pass(prompt_tokens=10, completion_tokens=2, cost_usd=0.01, tool_trace=[{"tool": "a"}], reasoning="r1", text="old")
    b = _Pass(prompt_tokens=5, completion_tokens=3, cost_usd=0.02, tool_trace=[{"tool": "b"}], reasoning="r2", text="new")
    m = merge_chat_pass(a, b)
    assert m.text == "new"
    assert m.prompt_tokens == 15
    assert m.completion_tokens == 5
    assert abs(m.cost_usd - 0.03) < 1e-9
    assert m.tool_trace == [{"tool": "a"}, {"tool": "b"}]
    assert m.reasoning == "r1\n\nr2"
