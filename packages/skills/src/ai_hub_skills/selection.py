"""Skill selection pipeline: keyword → intent heuristics → policy filters → budget."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from ai_hub_skills.manifest import SkillRiskLevel, SkillStatus
from ai_hub_skills.progressive import SkillPackage

# Cheap intent lexicon (no LLM). Message → intent tags.
_INTENT_LEXICON: list[tuple[str, tuple[str, ...]]] = [
    ("diagnose", ("5xx", "500", "502", "503", "504", "incident", "outage", "ошибк", "пада", "crash", "rca")),
    ("implement", ("implement", "добав", "сделай", "напиши код", "feature", "реализуй")),
    ("refactor", ("рефактор", "refactor", "clean up", "упрости")),
    ("review", ("review", "ревью", "проверь pr", "code review")),
    ("debug", ("debug", "баг", "bug", "почему не", "stacktrace", "traceback")),
    ("document", ("документ", "readme", "тз", "спецификац", "docx", "гост", "runbook", "adr")),
    ("present", ("презентац", "pptx", "слайд", "pitch", "deck")),
    ("plan", ("план", "спланируй", "roadmap", "разбей", "decompos")),
    ("secure", ("security", "owasp", "уязвим", "threat", "секрет")),
    ("deploy", ("deploy", "docker", "ci/cd", "rollback", "релиз", "release")),
    ("analyze_data", ("анализ данных", "chart", "csv", "метрик", "dashboard")),
    ("meeting", ("встреч", "meeting", "transcript", "созвон", "action items")),
]


@dataclass
class SelectionReason:
    skill_id: str
    reasons: list[str] = field(default_factory=list)
    score: float = 0.0


@dataclass
class SelectionResult:
    selected: list[SkillPackage]
    reasons: list[SelectionReason]
    intents: list[str]
    rejected: list[SelectionReason] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    dependency_order: list[str] = field(default_factory=list)


def detect_intents(message: str) -> list[str]:
    low = (message or "").lower()
    hits: list[str] = []
    for intent, keys in _INTENT_LEXICON:
        if any(k in low for k in keys):
            hits.append(intent)
    return hits


def select_skills(
    packages: dict[str, SkillPackage],
    *,
    message: str,
    mode: str = "ask",
    pinned: Iterable[str] | None = None,
    disabled: Iterable[str] | None = None,
    available_tools: set[str] | None = None,
    disable_auto: bool = False,
    limit: int = 6,
    total_token_budget: int = 12000,
) -> SelectionResult:
    """Select skills without a per-turn LLM call (rules + keywords + intents)."""
    pinned_ids = [p for p in (pinned or []) if p]
    disabled_ids = set(disabled or [])
    mode_l = (mode or "ask").lower()
    intents = detect_intents(message)
    low = (message or "").lower()
    tools = available_tools

    candidates: dict[str, SelectionReason] = {}

    def add(sid: str, reason: str, score: float) -> None:
        if sid in disabled_ids or sid not in packages:
            return
        pkg = packages[sid]
        m = pkg.manifest
        if m.status in {
            SkillStatus.DISABLED,
            SkillStatus.DEPRECATED,
            SkillStatus.DRAFT,
            SkillStatus.QUARANTINED,
            SkillStatus.VALIDATED,
        }:
            if sid not in pinned_ids:
                return
        if getattr(m, "revoked", False):
            return
        if mode_l not in m.allowed_modes:
            return
        rec = candidates.setdefault(sid, SelectionReason(skill_id=sid))
        if reason not in rec.reasons:
            rec.reasons.append(reason)
        rec.score += score

    warnings: list[str] = []

    # 1) Pinned always considered — warn if incompatible / untrusted
    for sid in pinned_ids:
        pkg = packages.get(sid)
        if not pkg:
            warnings.append(f"pinned_missing:{sid}")
            continue
        m = pkg.manifest
        if m.status in {SkillStatus.QUARANTINED, SkillStatus.DISABLED}:
            warnings.append(f"pinned_unsafe_status:{sid}:{m.status.value}")
        if m.status == SkillStatus.DEPRECATED:
            warnings.append(f"pinned_deprecated:{sid}")
        if mode_l not in m.allowed_modes:
            warnings.append(f"pinned_incompatible_mode:{sid}:{mode_l}")
            continue
        add(sid, "pinned", 100.0)

    if not disable_auto:
        def _excluded(m) -> bool:
            exc = [k.lower() for k in (m.triggers.exclude or [])]
            return bool(exc) and any(e in low for e in exc)

        # 2) Keyword triggers from manifests
        for sid, pkg in packages.items():
            m = pkg.manifest
            if m.status != SkillStatus.APPROVED and m.status != SkillStatus.REVIEWED:
                continue
            if _excluded(m):
                continue
            inc = [k.lower() for k in (m.triggers.include or [])]
            if inc and any(k in low for k in inc):
                add(sid, "keyword", 10.0 + min(5.0, sum(1 for k in inc if k in low)))

        # 3) Intent overlap boosts keyword hits (avoids FP from broad intents alone)
        for sid, rec in list(candidates.items()):
            if "keyword" not in rec.reasons and "pinned" not in rec.reasons:
                continue
            pkg = packages[sid]
            m = pkg.manifest
            if _excluded(m):
                continue
            overlap = set(m.intents or []) & set(intents)
            if overlap:
                add(sid, f"intent:{','.join(sorted(overlap))}", 8.0 * len(overlap))

        # 4) Intent-only fallback when no keyword skill matched (ambiguous / long asks)
        keyword_hit = any("keyword" in r.reasons for r in candidates.values())
        if not keyword_hit and intents and len(low.split()) >= 4:
            for sid, pkg in packages.items():
                m = pkg.manifest
                if m.status not in {SkillStatus.APPROVED, SkillStatus.REVIEWED}:
                    continue
                if _excluded(m):
                    continue
                overlap = set(m.intents or []) & set(intents)
                if overlap:
                    add(sid, f"intent:{','.join(sorted(overlap))}", 6.0 * len(overlap))

    rejected: list[SelectionReason] = []
    ranked = sorted(candidates.values(), key=lambda r: r.score, reverse=True)

    selected: list[SkillPackage] = []
    reasons_out: list[SelectionReason] = []
    tokens_used = 0
    limit = max(1, min(int(limit), 12))

    for rec in ranked:
        pkg = packages[rec.skill_id]
        m = pkg.manifest
        # Tool availability: required tools must be subset if we know the set
        if tools is not None and m.required_tools:
            missing = [t for t in m.required_tools if t not in tools and not t.startswith("local_")]
            # Allow hub-native aliases
            native_ok = {
                "observability.search",
                "incidents.read",
                "github.search_commits",
            }
            missing = [t for t in missing if t not in native_ok]
            # Soft: don't hard-fail unknown future tools — record reason
            if missing and m.risk_level in {
                SkillRiskLevel.EXECUTE,
                SkillRiskLevel.PRODUCTION_CHANGE,
            }:
                rejected.append(
                    SelectionReason(rec.skill_id, [f"missing_tools:{','.join(missing)}"], rec.score)
                )
                continue

        # Charge progressive/partial size, not the full declared budget
        # (otherwise 3×3500 already exhausts a 12k turn budget).
        body_est = max(400, min(m.context_budget_tokens, (len(pkg.body) // 4) + 200))
        cost = body_est
        if selected and tokens_used + cost > total_token_budget:
            rejected.append(SelectionReason(rec.skill_id, ["token_budget"], rec.score))
            continue

        selected.append(pkg)
        reasons_out.append(rec)
        tokens_used += cost
        if len(selected) >= limit:
            break

    # Expand version-pinned dependencies; reject cycles/conflicts
    dep_order: list[str] = []
    if selected:
        from ai_hub_skills.deps import resolve_dependencies

        manifests = {sid: packages[sid].manifest for sid in packages}
        root_ids = [p.manifest.id for p in selected]
        res = resolve_dependencies(root_ids, manifests=manifests)
        if not res.ok:
            for err in res.errors:
                rejected.append(SelectionReason("_deps", [err], 0.0))
                warnings.append(err)
            # Drop selection that pulls broken deps
            bad = {e.split(":")[1] for e in res.errors if e.startswith("dependency_cycle:")}
            bad |= {e.split(":")[1] for e in res.errors if e.startswith("missing_dependency:")}
            if bad:
                selected = [p for p in selected if p.manifest.id not in bad]
                reasons_out = [r for r in reasons_out if r.skill_id not in bad]
        else:
            dep_order = res.order
            # Prepend missing deps into selection (JIT — still under limit)
            have = {p.manifest.id for p in selected}
            for sid in res.order:
                if sid in have or sid not in packages:
                    continue
                if len(selected) >= limit:
                    warnings.append(f"dep_omitted_budget:{sid}")
                    break
                selected.insert(0, packages[sid])
                reasons_out.insert(
                    0, SelectionReason(sid, ["dependency_of:" + ",".join(root_ids)], 1.0)
                )
                have.add(sid)

    return SelectionResult(
        selected=selected,
        reasons=reasons_out,
        intents=intents,
        rejected=rejected,
        warnings=warnings,
        dependency_order=dep_order,
    )
