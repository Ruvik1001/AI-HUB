"""User model / thinking preferences → tier + prompt hints."""

from __future__ import annotations

from dataclasses import dataclass

VALID_TIERS = frozenset({"auto", "nano", "cheap", "standard", "strong"})
VALID_THINKING = frozenset({"auto", "minimal", "low", "medium", "high"})

# When model=auto, thinking nudges the cost tier
THINKING_TO_TIER = {
    "minimal": "nano",
    "low": "cheap",
    "medium": "standard",
    "high": "strong",
}

# Fallback only when message is empty — real auto uses estimate_auto_depth()
MODE_TO_THINKING = {
    "ask": "low",
    "plan": "medium",
    "agent": "medium",
    "debug": "high",
    "multitask": "medium",
}

_TIER_ORDER = ("nano", "cheap", "standard", "strong")
_THINK_ORDER = ("minimal", "low", "medium", "high")


def estimate_auto_depth(
    message: str,
    *,
    session_mode: str = "ask",
    has_image: bool = False,
    has_files: bool = False,
) -> tuple[str, str]:
    """Score the user turn → (thinking, tier). Used when pref is auto."""
    text = (message or "").strip()
    low = text.lower()
    compact = low.strip("!?.… ").strip()

    trivial = {
        "привет",
        "здравствуй",
        "здравствуйте",
        "hi",
        "hello",
        "hey",
        "ку",
        "йо",
        "ок",
        "ok",
        "ага",
        "угу",
        "да",
        "нет",
        "спасибо",
        "thanks",
        "thank you",
        "пока",
        "доброе утро",
        "добрый день",
        "добрый вечер",
    }
    if not text or compact in trivial or (len(text) < 12 and "?" not in text):
        return "minimal", "nano"

    score = 0
    n = len(text)
    if n < 50:
        score -= 1
    elif n > 600:
        score += 3
    elif n > 250:
        score += 2
    elif n > 120:
        score += 1

    score += {
        "ask": -1,
        "plan": 1,
        "agent": 0,
        "debug": 2,
        "multitask": 1,
    }.get(session_mode, 0)

    if has_image:
        score += 2
    if has_files:
        score += 1
    if text.count("?") >= 2 or text.count("\n") >= 4:
        score += 1
    if "```" in text or "def " in text or "function " in text or "SELECT " in text.upper():
        score += 2

    for kw in (
        "что такое",
        "who is",
        "сколько",
        "когда",
        "перевод",
        "translate",
        "кратко",
        "одной фразой",
        "yes/no",
    ):
        if kw in low:
            score -= 1

    for kw in (
        "напиши",
        "сделай",
        "код",
        "функци",
        "класс ",
        "api",
        "endpoint",
        "sql",
        "docker",
        "как ",
        "объясни",
        "сравни",
        "план",
        "помоги",
        "исправ",
        "fix",
        "баг",
        "bug",
    ):
        if kw in low:
            score += 1

    for kw in (
        "презент",
        "презу",
        "pptx",
        "слайд",
        "архитектур",
        "спроектир",
        "рефактор",
        "миграц",
        "production",
        "уязвим",
        "security",
        "разбери",
        "проанализир",
        "почему не",
        "root cause",
        "астра",
        "качеств",
        "постарайся",
        "многошаг",
        "end-to-end",
        "e2e",
    ):
        if kw in low:
            score += 3

    if score <= -1:
        return "minimal", "nano"
    if score <= 1:
        return "low", "cheap"
    if score <= 4:
        return "medium", "standard"
    return "high", "strong"

THINKING_LABELS = {
    "auto": "auto",
    "minimal": "мин.",
    "low": "низк.",
    "medium": "средн.",
    "high": "высок.",
}

THINKING_SYSTEM = {
    "minimal": "Отвечай максимально кратко, без размышлений вслух.",
    "low": "Коротко по сути; длинные рассуждения не нужны.",
    "medium": "Продумай ответ; ключевые шаги можно показать кратко.",
    "high": (
        "Глубоко разбери задачу: гипотезы, риски, краевые случаи. "
        "Сначала рассуждение, затем чёткий итог."
    ),
}


@dataclass
class ResolvedPrefs:
    model_pref: str  # auto|nano|...
    thinking: str  # resolved concrete thinking (not auto)
    tier: str | None  # concrete tier to pass to router (None = let mode decide)
    thinking_system: str
    boost: bool = False


def resolve_prefs(
    *,
    model_pref: str | None,
    thinking_pref: str | None,
    session_mode: str,
    request_tier: str | None = None,
    agent_tier: str | None = None,
    operator_on: bool = False,
    boost: bool = False,
    message: str | None = None,
    has_image: bool = False,
    has_files: bool = False,
) -> ResolvedPrefs:
    model_pref = (model_pref or "auto").lower()
    if model_pref not in VALID_TIERS:
        model_pref = "auto"
    thinking_pref = (thinking_pref or "auto").lower()
    if thinking_pref not in VALID_THINKING:
        thinking_pref = "auto"

    auto_think, auto_tier = estimate_auto_depth(
        message or "",
        session_mode=session_mode,
        has_image=has_image,
        has_files=has_files,
    )

    if thinking_pref == "auto":
        thinking = auto_think
    else:
        thinking = thinking_pref

    # Cost tier: explicit request → user model pref → message-aware auto → thinking map.
    # Agent persona must NOT bump billing when model=auto (auto-route "security" → strong).
    if request_tier and request_tier in VALID_TIERS - {"auto"}:
        tier: str | None = request_tier
    elif model_pref != "auto":
        tier = model_pref
    elif agent_tier and agent_tier in VALID_TIERS - {"auto"}:
        # Explicit agent pick only (caller passes agent_tier=None for auto-route)
        base = auto_tier if thinking_pref == "auto" else (THINKING_TO_TIER.get(thinking) or "cheap")
        bi, ai = _TIER_ORDER.index(base), _TIER_ORDER.index(agent_tier)
        tier = _TIER_ORDER[min(bi + 1, ai, len(_TIER_ORDER) - 1)] if ai > bi else base
    elif thinking_pref == "auto":
        # Both auto: use scored tier (not "always medium→standard")
        tier = auto_tier
    else:
        # Thinking pinned, model auto → follow thinking ladder
        tier = THINKING_TO_TIER.get(thinking)

    # If model is auto but thinking was pinned lower/higher, keep tier consistent
    # unless request/model pinned above already handled.
    if model_pref == "auto" and thinking_pref != "auto" and tier:
        mapped = THINKING_TO_TIER.get(thinking)
        if mapped and _TIER_ORDER.index(mapped) > _TIER_ORDER.index(tier):
            tier = mapped

    # Operator floor (ops work — don't dump to nano)
    if operator_on and tier in (None, "nano"):
        tier = "cheap"
    # Do NOT force medium thinking in operator — keep scored depth

    do_boost = boost
    if operator_on:
        do_boost = True
    if model_pref == "auto" and thinking == "high" and not operator_on:
        do_boost = True

    return ResolvedPrefs(
        model_pref=model_pref,
        thinking=thinking,
        tier=tier,
        thinking_system=THINKING_SYSTEM.get(thinking, ""),
        boost=do_boost,
    )


def format_usage_footer(
    *,
    model: str,
    tier: str,
    thinking: str,
    prompt_tokens: int,
    completion_tokens: int,
    cost_usd: float,
    provider: str | None = None,
    mocked: bool = False,
) -> str:
    think = THINKING_LABELS.get(thinking, thinking)
    cost = f"${cost_usd:.6f}" if cost_usd < 0.01 else f"${cost_usd:.4f}"
    bits = [
        f"model: {model}",
        f"tier: {tier}",
        f"think: {think}",
        f"in: {prompt_tokens}",
        f"out: {completion_tokens}",
        f"cost: {cost}",
    ]
    # caller may append pref via provider None — keep footer compact; pref shown in whoami
    if provider:
        bits.insert(1, f"via: {provider}")
    if mocked:
        bits.append("mock")
    return "📊 " + " · ".join(bits)
