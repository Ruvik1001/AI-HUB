"""Skills catalog + evaluation dashboard API."""

from __future__ import annotations

from ai_hub_skills.eval_runner import compare_versions, run_all_evals, run_skill_evals
from fastapi import APIRouter, Depends, HTTPException, Query

from ai_hub_api.deps import AuthContext, get_current_user
from ai_hub_api.state import SKILL_CATALOG

router = APIRouter(tags=["skills"])


@router.get("/api/v1/skills")
async def list_skills(
    include_disabled: bool = Query(False),
    category: str | None = None,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    _ = ctx
    items = [m.to_public_dict() for m in SKILL_CATALOG.list_manifests(include_disabled=include_disabled)]
    if category:
        items = [i for i in items if i.get("category") == category]
    return {
        "skills": items,
        "presets": SKILL_CATALOG.list_presets(),
        "load_errors": SKILL_CATALOG.load_errors,
        "note": "Skills are procedures (how). Agents are personas (who).",
    }


@router.get("/api/v1/skills/evals/dashboard")
async def skills_eval_dashboard(
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    _ = ctx
    reports = run_all_evals(catalog=SKILL_CATALOG)
    return {
        "skills": len(reports),
        "reports": [r.to_dict() for r in reports],
        "totals": {
            "passed": sum(r.passed for r in reports),
            "failed": sum(r.failed for r in reports),
            "false_positive": sum(r.false_positive for r in reports),
            "false_negative": sum(r.false_negative for r in reports),
            "avg_success_rate": round(
                (sum(r.success_rate for r in reports) / len(reports)) if reports else 0.0,
                3,
            ),
        },
    }


@router.post("/api/v1/skills/select")
async def preview_skill_selection(
    body: dict,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    """Dry-run selection — shows which skills would apply and why."""
    _ = ctx
    message = str(body.get("message") or "")
    mode = str(body.get("mode") or "ask")
    pinned = body.get("skill_ids") or body.get("pinned") or []
    disabled = body.get("disabled_skills") or []
    preset = body.get("skill_preset") or body.get("preset")
    sel = SKILL_CATALOG.select(
        message=message,
        mode=mode,
        pinned=list(pinned) if isinstance(pinned, list) else [],
        disabled=list(disabled) if isinstance(disabled, list) else [],
        disable_auto=bool(body.get("disable_auto_skills")),
        preset=str(preset) if preset else None,
        limit=int(body.get("limit") or 8),
    )
    return {
        "intents": sel.intents,
        "selected": [
            {
                "id": r.skill_id,
                "reasons": r.reasons,
                "score": round(r.score, 2),
                "name": next(
                    (p.manifest.name for p in sel.selected if p.manifest.id == r.skill_id),
                    r.skill_id,
                ),
            }
            for r in sel.reasons
        ],
        "rejected": [
            {"id": r.skill_id, "reasons": r.reasons, "score": round(r.score, 2)}
            for r in sel.rejected
        ],
    }


@router.get("/api/v1/skills/{skill_id}/evals")
async def skill_evals(
    skill_id: str,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    _ = ctx
    if not SKILL_CATALOG.get_package(skill_id):
        raise HTTPException(404, "Skill not found")
    report = run_skill_evals(skill_id, catalog=SKILL_CATALOG)
    return report.to_dict()


@router.post("/api/v1/skills/{skill_id}/evals/compare")
async def skill_evals_compare(
    skill_id: str,
    body: dict,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    """Compare current eval report to a previously captured report dict in body.baseline."""
    _ = ctx
    if not SKILL_CATALOG.get_package(skill_id):
        raise HTTPException(404, "Skill not found")
    current = run_skill_evals(skill_id, catalog=SKILL_CATALOG)
    baseline_raw = body.get("baseline") or {}
    from ai_hub_skills.eval_runner import EvalCaseResult, EvalReport

    baseline = EvalReport(
        skill_id=skill_id,
        version=str(baseline_raw.get("version") or "0"),
        results=[
            EvalCaseResult(
                case_id=str(r.get("case_id") or ""),
                skill_id=skill_id,
                passed=bool(r.get("passed")),
                selected=list(r.get("selected") or []),
                detail=str(r.get("detail") or ""),
            )
            for r in (baseline_raw.get("results") or [])
        ],
        false_positive=int(baseline_raw.get("false_positive") or 0),
        false_negative=int(baseline_raw.get("false_negative") or 0),
        passed=int(baseline_raw.get("passed") or 0),
        failed=int(baseline_raw.get("failed") or 0),
    )
    return {"current": current.to_dict(), "delta": compare_versions(baseline, current)}


@router.get("/api/v1/skills/{skill_id}")
async def get_skill(
    skill_id: str,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    _ = ctx
    pkg = SKILL_CATALOG.get_package(skill_id)
    if not pkg:
        raise HTTPException(404, "Skill not found")
    return {
        "manifest": pkg.manifest.to_public_dict(),
        "version": pkg.manifest.version,
        "status": pkg.manifest.status.value,
        "trust_level": pkg.manifest.trust_level.value,
        "risk_level": pkg.manifest.risk_level.value,
        "triggers": pkg.manifest.triggers.model_dump(),
        "intents": pkg.manifest.intents,
        "required_tools": pkg.manifest.required_tools,
        "content_hash": pkg.manifest.content_hash,
        "summary": pkg.manifest.summary,
        "body_preview": (pkg.body or "")[:1200],
    }
