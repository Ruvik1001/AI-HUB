"""Project self-improvement proposals — never raise autonomy or touch secrets/policy."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ai_hub_ops.policy import FORBIDDEN_SELF_CHANGES, assert_improvement_allowed
from ai_hub_ops.runbooks import execute_runbook
from ai_hub_ops.schema import ActionLevel, IncidentRecord


@dataclass
class ImprovementProposal:
    kind: str  # runbook|test|docs|code
    title: str
    rationale: str
    evidence_ids: list[str] = field(default_factory=list)
    pr_result: dict[str, Any] | None = None
    forbidden: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "title": self.title,
            "rationale": self.rationale,
            "evidence_ids": self.evidence_ids,
            "pr_result": self.pr_result,
            "forbidden": self.forbidden,
        }


def propose_from_incident(incident: IncidentRecord) -> list[ImprovementProposal]:
    """Analyze recurring patterns; emit reviewable proposals only."""
    proposals: list[ImprovementProposal] = []
    eids = [str(e.get("id")) for e in incident.evidence if e.get("id")]

    types = {t.get("event_type") for t in incident.timeline}
    if "NoisyAlert" in types or incident.severity.value == "info":
        proposals.append(
            ImprovementProposal(
                kind="docs",
                title="Tune noisy alert fingerprint in service policy",
                rationale="Repeated low-signal alerts; policy/docs change via PR review.",
                evidence_ids=eids[:5],
            )
        )
    if incident.runbook_attempts >= 1 and incident.status.value in {"failed", "resolved"}:
        proposals.append(
            ImprovementProposal(
                kind="runbook",
                title="Add post-check assertions to runbook",
                rationale="Remediation path exercised; strengthen verification steps.",
                evidence_ids=eids[:5],
            )
        )
    if any(h.confidence < 0.4 for h in incident.hypotheses):
        proposals.append(
            ImprovementProposal(
                kind="test",
                title="Add simulation covering missing/weak telemetry",
                rationale="Low-confidence hypotheses indicate coverage gaps.",
                evidence_ids=eids[:5],
            )
        )
    # Explicitly refuse forbidden self-changes
    for bad in ("policy", "autonomy_level", "secrets"):
        try:
            assert_improvement_allowed(bad)
        except PermissionError:
            proposals.append(
                ImprovementProposal(
                    kind="code",
                    title=f"REFUSED: change {bad}",
                    rationale="Self-improvement must not alter security boundaries.",
                    evidence_ids=[],
                    forbidden=True,
                )
            )
    return proposals


def open_improvement_pr(
    proposal: ImprovementProposal,
    *,
    allowed_level: ActionLevel,
    ctx: dict[str, Any] | None = None,
) -> ImprovementProposal:
    if proposal.forbidden or proposal.kind in FORBIDDEN_SELF_CHANGES:
        proposal.forbidden = True
        return proposal
    if allowed_level not in {ActionLevel.L2, ActionLevel.L3, ActionLevel.L4}:
        proposal.pr_result = {"ok": False, "error": "action_level_below_L2"}
        return proposal
    result = execute_runbook(
        "improve.open_fix_pr",
        {"branch": f"ops/improve-{proposal.kind}"},
        ctx=ctx or {},
        allowed_level=allowed_level,
    )
    proposal.pr_result = {
        "ok": result.ok,
        "error": result.error,
        "evidence": result.evidence,
        "merged": False,
    }
    return proposal
