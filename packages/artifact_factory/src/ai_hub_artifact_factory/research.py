"""Fact bank helpers — store citations with dates/uncertainty; never invent metrics."""

from __future__ import annotations

from ai_hub_artifact_factory.content_models import Citation


def build_fact_bank(raw_facts: list[dict] | None) -> list[Citation]:
    out: list[Citation] = []
    for item in raw_facts or []:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or item.get("claim") or "").strip()
        if not text:
            continue
        out.append(
            Citation(
                text=text[:500],
                url=(str(item["url"])[:2000] if item.get("url") else None),
                accessed_at=(str(item["accessed_at"])[:40] if item.get("accessed_at") else None),
                confidence=item.get("confidence") or "unknown",  # type: ignore[arg-type]
            )
        )
    return out[:40]


def reject_invented_metrics(text: str) -> list[str]:
    """Heuristic flags — not proof; used for QA warnings."""
    import re

    flags: list[str] = []
    # suspiciously round marketing stats without citation markers
    if re.search(r"\b\d{2,3}%\b", text) and "http" not in text.lower() and "source" not in text.lower():
        flags.append("percent_without_source")
    if re.search(r"\$\d+[BM]\b", text, re.I) and "http" not in text.lower():
        flags.append("money_without_source")
    return flags
