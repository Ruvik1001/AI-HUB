"""Regression gate for skill / selector / routing / tool-schema changes.

A change does not pass without required evals or a documented waiver.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml

from ai_hub_skills.catalog import SkillCatalog
from ai_hub_skills.eval_runner import run_all_evals, run_skill_evals
from ai_hub_skills.execution_eval import run_all_execution_evals, run_execution_evals

ChangeKind = Literal[
    "skill",
    "selector",
    "model_routing",
    "tool_schema",
    "quality_spec",
]


@dataclass
class EvalWaiver:
    skill_id: str | None
    change_kind: ChangeKind
    reason: str
    owner: str
    expires_at: str | None = None
    ticket: str | None = None
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def active(self, *, now: datetime | None = None) -> bool:
        if not self.expires_at:
            return True
        try:
            exp = datetime.fromisoformat(self.expires_at.replace("Z", "+00:00"))
        except ValueError:
            return False
        return (now or datetime.now(UTC)) <= exp


@dataclass
class GateResult:
    ok: bool
    change_kind: ChangeKind
    selection_ok: bool
    execution_ok: bool
    waived: bool
    failures: list[str] = field(default_factory=list)
    reports: dict[str, Any] = field(default_factory=dict)
    waiver: EvalWaiver | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "change_kind": self.change_kind,
            "selection_ok": self.selection_ok,
            "execution_ok": self.execution_ok,
            "waived": self.waived,
            "failures": self.failures,
            "reports": self.reports,
            "waiver": None
            if not self.waiver
            else {
                "skill_id": self.waiver.skill_id,
                "change_kind": self.waiver.change_kind,
                "reason": self.waiver.reason,
                "owner": self.waiver.owner,
                "expires_at": self.waiver.expires_at,
                "ticket": self.waiver.ticket,
            },
        }


def load_waivers(path: Path) -> list[EvalWaiver]:
    if not path.exists():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    items = raw.get("waivers") if isinstance(raw, dict) else raw
    out: list[EvalWaiver] = []
    for w in items or []:
        if not isinstance(w, dict):
            continue
        out.append(
            EvalWaiver(
                skill_id=w.get("skill_id"),
                change_kind=w.get("change_kind") or "skill",  # type: ignore[arg-type]
                reason=str(w.get("reason") or ""),
                owner=str(w.get("owner") or ""),
                expires_at=w.get("expires_at"),
                ticket=w.get("ticket"),
                created_at=str(w.get("created_at") or datetime.now(UTC).isoformat()),
            )
        )
    return out


def find_waiver(
    waivers: list[EvalWaiver],
    *,
    change_kind: ChangeKind,
    skill_id: str | None,
) -> EvalWaiver | None:
    for w in waivers:
        if not w.active():
            continue
        if w.change_kind != change_kind:
            continue
        if skill_id and w.skill_id and w.skill_id != skill_id:
            continue
        if not w.reason or not w.owner:
            continue
        return w
    return None


def run_regression_gate(
    *,
    change_kind: ChangeKind,
    skill_id: str | None = None,
    catalog: SkillCatalog | None = None,
    waivers: list[EvalWaiver] | None = None,
    waiver_path: Path | None = None,
    require_execution: bool = True,
    min_selection_rate: float = 0.8,
    min_execution_score: float = 0.7,
) -> GateResult:
    """Mandatory evals for skill/selector/routing/tool-schema changes, or documented waiver."""
    cat = catalog or SkillCatalog()
    loaded = waivers if waivers is not None else load_waivers(
        waiver_path or Path(__file__).resolve().parent.parent.parent / "evals" / "WAIVERS.yaml"
    )
    waiver = find_waiver(loaded, change_kind=change_kind, skill_id=skill_id)

    failures: list[str] = []
    selection_ok = True
    execution_ok = True
    reports: dict[str, Any] = {}

    # Selection evals
    if skill_id:
        sel = run_skill_evals(skill_id, catalog=cat)
        reports["selection"] = sel.to_dict()
        if sel.results and sel.success_rate < min_selection_rate:
            selection_ok = False
            failures.append(f"selection_rate:{sel.success_rate:.3f}<{min_selection_rate}")
    else:
        all_sel = run_all_evals(catalog=cat)
        reports["selection_all"] = {
            "skills": len(all_sel),
            "failed": [r.skill_id for r in all_sel if r.failed],
        }
        bad = [r for r in all_sel if r.results and r.success_rate < min_selection_rate]
        if bad:
            selection_ok = False
            failures.append(f"selection_regressions:{','.join(r.skill_id for r in bad)}")

    # Execution evals (required for skill / quality_spec; recommended for others)
    need_exec = require_execution or change_kind in {"skill", "quality_spec", "selector"}
    if need_exec:
        if skill_id:
            exe = run_execution_evals(skill_id, catalog=cat)
            reports["execution"] = exe.to_dict()
            if not exe.results:
                if change_kind in {"skill", "quality_spec"}:
                    execution_ok = False
                    failures.append("execution_fixtures_missing")
            elif exe.execution_score < min_execution_score or exe.failed:
                execution_ok = False
                failures.append(
                    f"execution_score:{exe.execution_score:.3f}<{min_execution_score}"
                    if exe.execution_score < min_execution_score
                    else f"execution_failed:{exe.failed}"
                )
        else:
            all_exe = run_all_execution_evals(catalog=cat)
            reports["execution_all"] = {
                "skills": len(all_exe),
                "failed": [r.skill_id for r in all_exe if r.failed],
                "scores": {r.skill_id: round(r.execution_score, 3) for r in all_exe},
            }
            bad_e = [r for r in all_exe if r.failed or r.execution_score < min_execution_score]
            if bad_e:
                execution_ok = False
                failures.append(f"execution_regressions:{','.join(r.skill_id for r in bad_e)}")

    hard_ok = selection_ok and execution_ok
    if hard_ok:
        return GateResult(
            ok=True,
            change_kind=change_kind,
            selection_ok=selection_ok,
            execution_ok=execution_ok,
            waived=False,
            failures=[],
            reports=reports,
        )

    if waiver:
        return GateResult(
            ok=True,
            change_kind=change_kind,
            selection_ok=selection_ok,
            execution_ok=execution_ok,
            waived=True,
            failures=failures,
            reports=reports,
            waiver=waiver,
        )

    return GateResult(
        ok=False,
        change_kind=change_kind,
        selection_ok=selection_ok,
        execution_ok=execution_ok,
        waived=False,
        failures=failures + ["missing_documented_waiver"],
        reports=reports,
    )
