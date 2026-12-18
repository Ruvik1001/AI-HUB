"""Skills catalog + evaluation dashboard + lifecycle API."""

from __future__ import annotations

from ai_hub_core.models import Role
from ai_hub_skills.eval_runner import compare_versions, run_all_evals, run_skill_evals
from ai_hub_skills.execution_eval import run_all_execution_evals, run_execution_evals
from ai_hub_skills.lifecycle import promote
from ai_hub_skills.manifest import SkillManifest, SkillStatus
from ai_hub_skills.trust import validate_import
from fastapi import APIRouter, Depends, HTTPException, Query

from ai_hub_api.deps import AuthContext, get_current_user, require_roles
from ai_hub_api.state import SKILL_CATALOG

router = APIRouter(tags=["skills"])


@router.get("/api/v1/skills")
async def list_skills(
    include_disabled: bool = Query(False),
    category: str | None = None,
    status: str | None = None,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    _ = ctx
    items = [m.to_public_dict() for m in SKILL_CATALOG.list_manifests(include_disabled=include_disabled)]
    if category:
        items = [i for i in items if i.get("category") == category]
    if status:
        items = [i for i in items if i.get("status") == status]
    return {
        "skills": items,
        "presets": SKILL_CATALOG.list_presets(),
        "load_errors": SKILL_CATALOG.load_errors,
        "lifecycle": ["draft", "validated", "reviewed", "approved", "deprecated", "disabled", "quarantined"],
        "note": "Skills are procedures (how). Agents are personas (who). Imported stay quarantined until review.",
    }


@router.get("/api/v1/skills/evals/dashboard")
async def skills_eval_dashboard(
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    _ = ctx
    sel_reports = run_all_evals(catalog=SKILL_CATALOG)
    exe_reports = run_all_execution_evals(catalog=SKILL_CATALOG)
    return {
        "skills": len(sel_reports),
        "selection": {
            "reports": [r.to_dict() for r in sel_reports],
            "totals": {
                "passed": sum(r.passed for r in sel_reports),
                "failed": sum(r.failed for r in sel_reports),
                "false_positive": sum(r.false_positive for r in sel_reports),
                "false_negative": sum(r.false_negative for r in sel_reports),
                "avg_success_rate": round(
                    (sum(r.success_rate for r in sel_reports) / len(sel_reports)) if sel_reports else 0.0,
                    3,
                ),
            },
        },
        "execution": {
            "reports": [r.to_dict() for r in exe_reports],
            "totals": {
                "passed": sum(r.passed for r in exe_reports),
                "failed": sum(r.failed for r in exe_reports),
                "avg_execution_score": round(
                    (sum(r.execution_score for r in exe_reports) / len(exe_reports)) if exe_reports else 0.0,
                    3,
                ),
            },
        },
        "note": "selection_score and execution_score are separate; do not conflate",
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
                "version": next(
                    (p.manifest.version for p in sel.selected if p.manifest.id == r.skill_id),
                    None,
                ),
            }
            for r in sel.reasons
        ],
        "rejected": [
            {"id": r.skill_id, "reasons": r.reasons, "score": round(r.score, 2)}
            for r in sel.rejected
        ],
        "warnings": list(getattr(sel, "warnings", []) or []),
        "dependency_order": list(getattr(sel, "dependency_order", []) or []),
        "explanation": (
            f"intents={sel.intents}; selected={[p.manifest.id for p in sel.selected]}; "
            f"policy=catalog+mode+budget+deps"
        ),
    }


@router.post("/api/v1/skills/import/validate")
async def skills_import_validate(
    body: dict,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    """Validate an imported skill package — never executes package code."""
    _ = ctx
    try:
        manifest = SkillManifest.model_validate(body.get("manifest") or {})
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"invalid_manifest:{exc}") from exc
    skill_md = str(body.get("skill_md") or body.get("body") or "")
    man_yaml = str(body.get("manifest_yaml") or "")
    report = validate_import(
        body=skill_md,
        manifest=manifest,
        provenance=body.get("provenance") if isinstance(body.get("provenance"), dict) else {},
        manifest_yaml=man_yaml,
        expected_content_hash=body.get("content_hash"),
    )
    return {
        "ok": report.ok,
        "findings": report.findings,
        "quarantined": report.quarantined,
        "executable_code_blocked": report.executable_code_blocked,
        "provenance": report.provenance,
        "license": report.license,
        "note": "Imported skills remain quarantined until human review + eval policy",
    }


@router.post("/api/v1/skills/{skill_id}/lifecycle")
async def skills_lifecycle(
    skill_id: str,
    body: dict,
    ctx: AuthContext = Depends(require_roles(Role.OWNER, Role.ADMIN)),
) -> dict:
    """Promote/demote skill status. Approve requires reviewed + eval evidence."""
    pkg = SKILL_CATALOG.get_package(skill_id)
    if not pkg:
        raise HTTPException(404, "Skill not found")
    target = str(body.get("target_status") or body.get("status") or "")
    if not target:
        raise HTTPException(400, "target_status required")

    eval_passed = body.get("eval_passed")
    exe_passed = body.get("execution_eval_passed")
    # Optional: run evals when approving without explicit flags
    if target == SkillStatus.APPROVED.value and eval_passed is None and exe_passed is None:
        if body.get("run_evals"):
            sel = run_skill_evals(skill_id, catalog=SKILL_CATALOG)
            exe = run_execution_evals(skill_id, catalog=SKILL_CATALOG)
            eval_passed = sel.failed == 0 and (sel.passed > 0 or not sel.results)
            # execution may be empty for non-priority skills — require pass only if fixtures exist
            exe_passed = True if not exe.results else (exe.failed == 0 and exe.execution_score >= 0.7)

    updated, result = promote(
        pkg.manifest,
        target,
        reviewer=str(body.get("reviewer") or ctx.user.email or ctx.user.id),
        eval_passed=eval_passed if isinstance(eval_passed, bool) else None,
        execution_eval_passed=exe_passed if isinstance(exe_passed, bool) else None,
        force=bool(body.get("force")),
    )
    if not result.ok or updated is None:
        raise HTTPException(400, result.to_dict())
    pkg.manifest = updated
    return {
        "manifest": updated.to_public_dict(),
        "lifecycle": result.to_dict(),
        "note": "In-memory until catalog reload; persist by editing manifest.yaml on disk",
    }


@router.get("/api/v1/skills/{skill_id}/evals")
async def skill_evals(
    skill_id: str,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    _ = ctx
    if not SKILL_CATALOG.get_package(skill_id):
        raise HTTPException(404, "Skill not found")
    sel = run_skill_evals(skill_id, catalog=SKILL_CATALOG)
    exe = run_execution_evals(skill_id, catalog=SKILL_CATALOG)
    return {
        "selection": sel.to_dict(),
        "execution": exe.to_dict(),
        "note": "Do not merge selection_score into execution_score",
    }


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
        "dependencies": pkg.manifest.dependencies,
        "supported_providers": pkg.manifest.supported_providers,
        "timeout_ms": pkg.manifest.timeout_ms,
        "input_schema": pkg.manifest.input_schema,
        "output_schema": pkg.manifest.output_schema,
        "content_hash": pkg.manifest.content_hash,
        "changelog": pkg.manifest.changelog,
        "summary": pkg.manifest.summary,
        "body_preview": (pkg.body or "")[:1200],
        "note": "Package body is prompt procedure text only — never executed as code",
    }
