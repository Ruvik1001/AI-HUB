"""Merge successive LLM chat passes (tokens, cost, tool_trace, reasoning)."""

from __future__ import annotations

from dataclasses import replace
from typing import TypeVar

T = TypeVar("T")


def merge_chat_pass(prev: T, nxt: T) -> T:
    """Accumulate usage across planner/worker/assembler (or repair) passes."""
    prev_trace = list(getattr(prev, "tool_trace", None) or [])
    next_trace = list(getattr(nxt, "tool_trace", None) or [])
    reasoning_parts = [
        x for x in [getattr(prev, "reasoning", None), getattr(nxt, "reasoning", None)] if x
    ]
    return replace(
        nxt,  # type: ignore[type-var]
        prompt_tokens=(getattr(prev, "prompt_tokens", 0) or 0)
        + (getattr(nxt, "prompt_tokens", 0) or 0),
        completion_tokens=(getattr(prev, "completion_tokens", 0) or 0)
        + (getattr(nxt, "completion_tokens", 0) or 0),
        cost_usd=(getattr(prev, "cost_usd", 0.0) or 0.0)
        + (getattr(nxt, "cost_usd", 0.0) or 0.0),
        tool_trace=(prev_trace + next_trace) or None,
        reasoning=("\n\n".join(reasoning_parts)[:12000] if reasoning_parts else None),
    )
