"""Skill lifecycle transitions — no approve without review/eval policy."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ai_hub_skills.manifest import SkillManifest, SkillStatus, SkillTrustLevel

# Allowed transitions (fail-closed elsewhere)
_TRANSITIONS: dict[SkillStatus, set[SkillStatus]] = {
    SkillStatus.DRAFT: {SkillStatus.VALIDATED, SkillStatus.DISABLED, SkillStatus.QUARANTINED},
    SkillStatus.VALIDATED: {
        SkillStatus.REVIEWED,
        SkillStatus.DRAFT,
        SkillStatus.DISABLED,
        SkillStatus.QUARANTINED,
    },
    SkillStatus.REVIEWED: {
        SkillStatus.APPROVED,
        SkillStatus.VALIDATED,
        SkillStatus.DISABLED,
        SkillStatus.DEPRECATED,
        SkillStatus.QUARANTINED,
    },
    SkillStatus.APPROVED: {
        SkillStatus.DEPRECATED,
        SkillStatus.DISABLED,
        SkillStatus.REVIEWED,  # demote for re-review
    },
    SkillStatus.DEPRECATED: {SkillStatus.DISABLED, SkillStatus.REVIEWED},
    SkillStatus.DISABLED: {SkillStatus.DRAFT, SkillStatus.QUARANTINED},
    SkillStatus.QUARANTINED: {SkillStatus.DRAFT, SkillStatus.DISABLED},
}


@dataclass
class LifecycleResult:
    ok: bool
    from_status: str
    to_status: str
    reason: str = ""
    policy_checks: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "from_status": self.from_status,
            "to_status": self.to_status,
            "reason": self.reason,
            "policy_checks": self.policy_checks,
            "warnings": self.warnings,
        }


def can_transition(current: SkillStatus, target: SkillStatus) -> bool:
    return target in _TRANSITIONS.get(current, set())


def promote(
    manifest: SkillManifest,
    target: SkillStatus | str,
    *,
    reviewer: str | None = None,
    eval_passed: bool | None = None,
    execution_eval_passed: bool | None = None,
    force: bool = False,
) -> tuple[SkillManifest | None, LifecycleResult]:
    """Apply lifecycle transition with policy. Returns (new_manifest|None, result)."""
    tgt = SkillStatus(target) if isinstance(target, str) else target
    cur = manifest.status
    checks: list[str] = []
    warnings: list[str] = []

    if manifest.revoked:
        return None, LifecycleResult(
            False, cur.value, tgt.value, "skill_revoked", ["revocation_blocks_promote"]
        )

    if not can_transition(cur, tgt) and not force:
        return None, LifecycleResult(
            False,
            cur.value,
            tgt.value,
            "illegal_transition",
            [f"allowed={sorted(s.value for s in _TRANSITIONS.get(cur, set()))}"],
        )

    if tgt == SkillStatus.VALIDATED:
        checks.append("static_schema_ok")
        if not manifest.license:
            return None, LifecycleResult(False, cur.value, tgt.value, "missing_license", checks)

    if tgt == SkillStatus.REVIEWED:
        if not reviewer:
            return None, LifecycleResult(
                False, cur.value, tgt.value, "reviewer_required", ["human_review_attribution"]
            )
        checks.append(f"reviewed_by:{reviewer}")
        if manifest.trust_level == SkillTrustLevel.IMPORTED:
            checks.append("imported_requires_explicit_review")

    if tgt == SkillStatus.APPROVED:
        # Never auto-approve imported / quarantined without review path
        if cur != SkillStatus.REVIEWED and not force:
            return None, LifecycleResult(
                False,
                cur.value,
                tgt.value,
                "approve_requires_reviewed",
                ["must_be_reviewed_first"],
            )
        if not reviewer and cur == SkillStatus.REVIEWED:
            warnings.append("approve_without_named_approver")
        if eval_passed is False:
            return None, LifecycleResult(
                False, cur.value, tgt.value, "selection_eval_failed", ["eval_policy"]
            )
        if execution_eval_passed is False:
            return None, LifecycleResult(
                False, cur.value, tgt.value, "execution_eval_failed", ["eval_policy"]
            )
        if eval_passed is None and execution_eval_passed is None and not force:
            return None, LifecycleResult(
                False,
                cur.value,
                tgt.value,
                "eval_evidence_required",
                ["pass_eval_passed_or_execution_eval_passed"],
            )
        checks.append("eval_policy_satisfied")
        if manifest.trust_level == SkillTrustLevel.IMPORTED:
            checks.append("imported_approved_after_review")

    note = f"\n[{cur.value}→{tgt.value}] reviewer={reviewer or '-'}"
    updated = manifest.model_copy(
        update={
            "status": tgt,
            "changelog": ((manifest.changelog or "") + note).strip(),
        }
    )
    return updated, LifecycleResult(
        True, cur.value, tgt.value, "ok", checks, warnings
    )
