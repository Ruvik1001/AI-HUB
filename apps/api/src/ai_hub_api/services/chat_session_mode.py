"""Session-mode heuristics (Ask/Plan/Agent/Debug CTA) — pure, no I/O."""

from __future__ import annotations

import re

WRITE_TOOLS = frozenset(
    {"local_write", "local_apply_patch", "local_run", "hub_file_write", "doc_create"}
)


def suggest_session_mode(
    message: str,
    *,
    current: str,
    tool_trace: list[dict] | None = None,
) -> tuple[str | None, str | None]:
    """Heuristic mode CTA — no extra LLM call."""
    low = (message or "").lower()
    cur = (current or "ask").lower()
    write_intent = any(
        k in low
        for k in (
            "implement",
            "почини",
            "исправ",
            "правь",
            "поправ",
            "сделай",
            "создай файл",
            "напиши код",
            "apply",
            "commit",
            "закоммить",
            "отрефактор",
            "refactor",
            "добавь",
            "удали файл",
            "fix",
            "patch",
            "патч",
        )
    )
    debug_intent = any(
        k in low
        for k in (
            "отладь",
            "debug",
            "stacktrace",
            "traceback",
            "почему падает",
            "reproduce",
            "не работает",
            "падает с",
        )
    )
    execute_plan = any(
        k in low
        for k in (
            "делай",
            "выполняй",
            "выполни план",
            "go ahead",
            "implement the plan",
            "примени план",
        )
    )
    ask_intent = bool(
        re.search(r"\b(что такое|объясни|сравни|what is|explain|compare)\b", low)
    ) and not write_intent and not debug_intent

    had_writes = False
    for step in tool_trace or []:
        if not isinstance(step, dict):
            continue
        name = str(step.get("tool") or "")
        if name in WRITE_TOOLS:
            had_writes = True
            break

    suggested: str | None = None
    reason: str | None = None
    if cur in {"ask", "plan"} and debug_intent:
        suggested, reason = "debug", "похоже на отладку — Debug удобнее"
    elif cur in {"ask", "plan"} and (write_intent or execute_plan):
        suggested, reason = "agent", "нужны правки в репо — переключись в Agent"
    elif cur == "plan" and execute_plan:
        suggested, reason = "agent", "пора выполнять план"
    elif cur in {"agent", "debug"} and ask_intent and not had_writes:
        suggested, reason = "ask", "вопрос без правок — Ask дешевле"

    if not suggested or suggested == cur:
        return None, None
    return suggested, reason
