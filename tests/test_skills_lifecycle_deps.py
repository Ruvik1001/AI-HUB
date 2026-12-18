"""Prompt 10: lifecycle, deps cycles, supply-chain size/hash, expanded execution suites."""

from __future__ import annotations

from ai_hub_skills.deps import resolve_dependencies
from ai_hub_skills.execution_eval import run_execution_evals
from ai_hub_skills.lifecycle import can_transition, promote
from ai_hub_skills.manifest import SkillManifest, SkillStatus, SkillTrustLevel
from ai_hub_skills.progressive import SkillPackage
from ai_hub_skills.selection import select_skills
from ai_hub_skills.trust import (
    MAX_SKILL_MD_BYTES,
    check_package_size,
    clear_revocations_for_tests,
    is_revoked,
    revoke_skill,
    validate_import,
)


def test_lifecycle_validated_and_approve_requires_eval():
    m = SkillManifest(
        id="demo-skill",
        name="Demo",
        status=SkillStatus.DRAFT,
        license="MIT",
        author="ai-hub",
    )
    assert can_transition(SkillStatus.DRAFT, SkillStatus.VALIDATED)
    m2, r = promote(m, SkillStatus.VALIDATED, reviewer="alice")
    assert r.ok and m2 and m2.status == SkillStatus.VALIDATED

    m3, r3 = promote(m2, SkillStatus.REVIEWED, reviewer="alice")
    assert r3.ok and m3.status == SkillStatus.REVIEWED

    bad, rbad = promote(m3, SkillStatus.APPROVED, reviewer="alice")
    assert not rbad.ok and bad is None
    assert rbad.reason == "eval_evidence_required"

    okm, rok = promote(
        m3,
        SkillStatus.APPROVED,
        reviewer="alice",
        eval_passed=True,
        execution_eval_passed=True,
    )
    assert rok.ok and okm and okm.status == SkillStatus.APPROVED


def test_imported_cannot_skip_to_approved():
    m = SkillManifest(
        id="imp",
        name="Imp",
        status=SkillStatus.QUARANTINED,
        trust_level=SkillTrustLevel.IMPORTED,
        license="MIT",
    )
    out, r = promote(m, SkillStatus.APPROVED, reviewer="bob", eval_passed=True, execution_eval_passed=True)
    assert not r.ok
    assert out is None


def test_dependency_cycle_rejected():
    a = SkillManifest(id="a", name="A", dependencies=["b"], version="1.0.0")
    b = SkillManifest(id="b", name="B", dependencies=["a"], version="1.0.0")
    res = resolve_dependencies(["a"], manifests={"a": a, "b": b})
    assert not res.ok
    assert any("dependency_cycle" in e for e in res.errors)


def test_dependency_version_pin_mismatch():
    a = SkillManifest(id="a", name="A", dependencies=["b@2.0.0"], version="1.0.0")
    b = SkillManifest(id="b", name="B", dependencies=[], version="1.0.0")
    res = resolve_dependencies(["a"], manifests={"a": a, "b": b})
    assert not res.ok
    assert any("version_mismatch" in e for e in res.errors)


def test_selection_warns_pinned_quarantined():
    pkg = SkillPackage(
        manifest=SkillManifest(
            id="q",
            name="Q",
            status=SkillStatus.QUARANTINED,
            trust_level=SkillTrustLevel.IMPORTED,
            allowed_modes=["ask", "debug", "agent", "plan", "multitask"],
        ),
        body="x",
    )
    sel = select_skills({"q": pkg}, message="hello", pinned=["q"], disable_auto=True, mode="ask")
    assert any("pinned_unsafe_status" in w for w in sel.warnings)


def test_package_size_limit():
    errs = check_package_size(manifest_yaml="id: x\n", skill_md="y" * (MAX_SKILL_MD_BYTES + 10))
    assert any("skill_md_too_large" in e for e in errs)


def test_validate_import_size_and_hash():
    m = SkillManifest(
        id="big",
        name="Big",
        trust_level=SkillTrustLevel.IMPORTED,
        license="MIT",
        author="v",
        source_uri="https://example.com/s",
        content_hash="deadbeef",
    )
    report = validate_import(
        body="ok",
        manifest=m,
        provenance={"source_uri": "https://example.com/s", "publisher": "v"},
        manifest_yaml="id: big\n",
        expected_content_hash="0000000000000000",
    )
    assert not report.ok
    assert any("content_hash_mismatch" in f for f in report.findings)


def test_revocation():
    clear_revocations_for_tests()
    revoke_skill("evil", "1.0.0")
    assert is_revoked("evil", "1.0.0")
    clear_revocations_for_tests()


EXTENDED_EXEC = [
    "app-security-review",
    "debugging-rca",
    "meeting-prep-summary",
    "requirements-to-plan",
    "database-migrations",
]


def test_extended_execution_suites_pass():
    for sid in EXTENDED_EXEC:
        report = run_execution_evals(sid)
        assert report.results, sid
        assert report.failed == 0, (sid, [r.detail for r in report.results if not r.passed])
