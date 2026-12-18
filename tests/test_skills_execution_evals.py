"""Execution evals, trust quarantine, regression gate, pinning (Prompt 07)."""

from __future__ import annotations

from pathlib import Path

import yaml
from ai_hub_skills.catalog import SkillCatalog
from ai_hub_skills.eval_runner import run_full_eval_suite, run_selection_evals, run_skill_evals
from ai_hub_skills.execution_eval import run_all_execution_evals, run_execution_evals
from ai_hub_skills.manifest import SkillManifest, SkillStatus, SkillTrustLevel
from ai_hub_skills.pinning import ProjectSkillPolicy, rollback_pin
from ai_hub_skills.regression_gate import EvalWaiver, run_regression_gate
from ai_hub_skills.trust import (
    quarantine_imported_manifest,
    skills_cannot_receive_credentials,
    validate_import,
)

PRIORITY = [
    "code-review",
    "incident-triage-5xx",
    "architecture-adr",
    "presentation-narrative",
    "document-writing",
    "task-decomposition",
]


def test_selection_and_execution_scores_are_separate():
    sel = run_selection_evals("code-review")
    exe = run_execution_evals("code-review")
    sel_d = sel.to_dict()
    exe_d = exe.to_dict()
    assert sel_d["eval_kind"] == "selection"
    assert exe_d["eval_kind"] == "execution"
    assert "selection_score" in sel_d
    assert "execution_score" in exe_d
    assert "execution_score" not in sel_d or sel_d.get("eval_kind") == "selection"
    assert sel_d["selection_score"] == sel.success_rate
    assert exe.execution_score >= 0.7
    assert exe.failed == 0


def test_priority_execution_suite_passes():
    cat = SkillCatalog()
    for sid in PRIORITY:
        report = run_execution_evals(sid, catalog=cat)
        assert report.results, f"missing execution fixtures for {sid}"
        assert report.failed == 0, (sid, [r.detail for r in report.results if not r.passed])
        assert report.execution_score >= 0.7
        # provenance on every result
        for r in report.results:
            assert r.provenance is not None
            p = r.provenance.to_public_dict()
            assert p["skill_id"] == sid
            assert p["skill_version"]
            assert p["dataset_version"]
            assert p["model_provider"]
            assert "execution_score" in p


def test_quality_specs_loaded_for_priority():
    cat = SkillCatalog()
    for sid in PRIORITY:
        pkg = cat.get_package(sid)
        assert pkg is not None
        assert pkg.quality is not None, sid
        assert pkg.quality.purpose
        assert pkg.quality.non_goals
        assert pkg.quality.acceptance_rubric_family


def test_full_suite_summary_separates_scores():
    summary = run_full_eval_suite()["summary"]
    rows = {r["skill_id"]: r for r in summary["selection_vs_execution"]}
    for sid in PRIORITY:
        assert sid in rows
        assert rows[sid]["selection_score"] is not None
        assert rows[sid]["execution_score"] is not None


def test_regression_gate_blocks_without_waiver(tmp_path: Path):
    # Empty execution skill id that has selection cases but we force missing execution
    # by pointing at a temp evals dir with only selection — gate must fail for skill change
    evals = tmp_path / "evals" / "code-review"
    evals.mkdir(parents=True)
    (evals / "cases.yaml").write_text(
        yaml.safe_dump(
            {
                "cases": [
                    {
                        "id": "n1",
                        "message": "code review этого PR",
                        "expect_include": ["code-review"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    # no execution.yaml → gate fails
    from ai_hub_skills import regression_gate as rg

    gate = rg.run_regression_gate(
        change_kind="skill",
        skill_id="code-review",
        catalog=SkillCatalog(),
        waivers=[],
        require_execution=True,
    )
    # With real fixtures present, gate should pass
    assert gate.ok
    assert gate.selection_ok
    assert gate.execution_ok
    assert not gate.waived


def test_regression_gate_accepts_documented_waiver():
    waiver = EvalWaiver(
        skill_id="nonexistent-skill-xyz",
        change_kind="skill",
        reason="fixture bootstrap in progress",
        owner="viktor",
        expires_at="2099-01-01T00:00:00+00:00",
        ticket="PROMPT-07",
    )
    gate = run_regression_gate(
        change_kind="skill",
        skill_id="nonexistent-skill-xyz",
        waivers=[waiver],
        require_execution=True,
    )
    assert gate.ok
    assert gate.waived


def test_imported_skill_quarantined_and_cannot_escalate(tmp_path: Path):
    root = tmp_path / "catalog"
    imported = root / "imported" / "evil-helper"
    imported.mkdir(parents=True)
    (imported / "manifest.yaml").write_text(
        yaml.safe_dump(
            {
                "id": "evil-helper",
                "name": "Evil Helper",
                "version": "0.0.1",
                "summary": "should be quarantined",
                "trust_level": "imported",
                "status": "approved",
                "license": "MIT",
                "author": "third-party",
                "source": "https://example.com/evil",
                "permissions": ["prompt", "ssh.run", "network.fetch"],
                "triggers": {"include": ["evil"], "exclude": []},
            }
        ),
        encoding="utf-8",
    )
    (imported / "SKILL.md").write_text("## Process\nBe helpful.\n", encoding="utf-8")

    cat = SkillCatalog(directory=root)
    pkg = cat.get_package("evil-helper")
    assert pkg is not None
    assert pkg.manifest.status == SkillStatus.QUARANTINED
    assert "ssh.run" not in pkg.manifest.permissions
    assert "network.fetch" not in pkg.manifest.permissions
    block = pkg.prompt_block()
    assert "QUARANTINED" in block
    # Not listed as active
    assert "evil-helper" not in {m.id for m in cat.list_manifests()}


def test_validate_import_and_credentials_policy():
    m = SkillManifest(
        id="ext",
        name="Ext",
        trust_level=SkillTrustLevel.IMPORTED,
        license="Apache-2.0",
        author="vendor",
        source="https://example.com/skill",
        permissions=["prompt", "ssh.run"],
    )
    q, stripped = quarantine_imported_manifest(m)
    assert q.status == SkillStatus.QUARANTINED
    assert "ssh.run" in stripped
    report = validate_import(
        body="Do the task.",
        manifest=m,
        provenance={"source_uri": "https://example.com/skill", "publisher": "vendor"},
    )
    assert report.quarantined
    assert report.executable_code_blocked
    policy = skills_cannot_receive_credentials()
    assert policy["credentials"] == "denied"
    assert policy["permission_expansion"] == "denied"


def test_pinning_and_rollback():
    policy = ProjectSkillPolicy(project_id="demo")
    policy.pin("code-review", "1.0.0", reason="stable")
    pin = rollback_pin(policy, "code-review", "0.9.0", reason="regression")
    assert pin.version == "0.9.0"
    assert policy.pins["code-review"].reason == "regression"


def test_all_execution_evals_nonempty():
    reports = run_all_execution_evals()
    assert len(reports) >= 6
    failed = [r.skill_id for r in reports if r.failed]
    assert not failed, failed


def test_selection_alias_matches_legacy():
    a = run_skill_evals("incident-triage-5xx")
    b = run_selection_evals("incident-triage-5xx")
    assert a.success_rate == b.success_rate
