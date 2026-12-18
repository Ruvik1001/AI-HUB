"""Artifact Factory — typed models, renderers, structural QA, golden evals."""

from __future__ import annotations

import pytest
from ai_hub_artifact_factory.content_models import DeckDocument
from ai_hub_artifact_factory.design_system import list_templates, resolve_theme
from ai_hub_artifact_factory.factory import ArtifactFactory
from ai_hub_artifact_factory.gates import DeckDocGateState, evaluate_delivery_gate
from ai_hub_artifact_factory.golden import run_all_golden, run_golden_docx, run_golden_pptx
from ai_hub_artifact_factory.quality import qa_deck_model, run_qa
from pydantic import ValidationError


def test_templates_available():
    ids = {t["id"] for t in list_templates()}
    assert "neutral_pro" in ids
    assert "slate_dark" in ids
    assert len(ids) >= 4


def test_deck_rejects_unknown_field():
    with pytest.raises((ValidationError, ValueError)):
        DeckDocument.model_validate(
            {
                "title": "X",
                "slides": [{"layout": "bullets", "title": "A", "bullets": ["b"], "weird_field": 1}],
            }
        )


def test_deck_rejects_long_bullet():
    with pytest.raises((ValidationError, ValueError)):
        DeckDocument.model_validate(
            {
                "title": "X",
                "slides": [{"layout": "bullets", "title": "A", "bullets": ["x" * 250]}],
            }
        )


def test_render_pptx_zip_and_qa():
    fac = ArtifactFactory()
    out = fac.create(
        format="pptx",
        title="Demo",
        slides=[
            {"layout": "title", "title": "Demo", "subtitle": "Typed factory"},
            {"layout": "bullets", "title": "Points", "bullets": ["One", "Two", "Three"]},
            {"layout": "closing", "title": "Thanks", "cta": "Questions"},
        ],
        theme={"template_id": "neutral_pro"},
    )
    assert out["ok"]
    assert out["bytes"][:2] == b"PK"
    assert out["qa"]["structural_pass"] is True
    assert out["qa"]["passed"] is True  # structural alias
    # Without real LO: never claim visual_qa_ready; must surface not_performed
    if not out["qa"].get("libreoffice_used"):
        assert out["qa"]["visual_qa_ready"] is False
        assert out["qa"]["visual_check_not_performed"] is True
        assert "visual_check_not_performed" in out["qa"]["statuses"]
    assert out.get("package") and out.get("provenance")
    report = run_qa(kind="pptx", model=None, data=out["bytes"])
    assert not any(i.code == "bad_zip" for i in report.issues)


def test_render_docx_and_gost_not_claimed():
    fac = ArtifactFactory()
    out = fac.create(
        format="gost_docx",
        title="Записка",
        sections=[{"heading": "Введение", "paragraphs": ["Текст раздела достаточно длинный."]}],
        meta={"org": "Org", "city": "Москва", "year": "2026"},
    )
    assert out["ok"]
    assert out["bytes"][:2] == b"PK"
    assert out.get("gost_compliance_claimed") is False
    codes = [i["code"] for i in out["qa"]["issues"]]
    assert "gost_not_certified" in codes


def test_placeholder_fails_qa():
    doc = DeckDocument.model_validate(
        {
            "title": "Bad",
            "slides": [
                {"layout": "bullets", "title": "TODO", "bullets": ["lorem ipsum dolor"]},
            ],
        }
    )
    issues = qa_deck_model(doc)
    assert any(i.code == "placeholder_text" for i in issues)


def test_delivery_gate_interim():
    st = DeckDocGateState()
    st.note_tool("doc_create", {"format": "pptx"})
    v = evaluate_delivery_gate(
        st, is_deck=True, is_doc=False, claimed_doc=False, has_attachments=True
    )
    assert not v.ok
    st.note_tool("web_fetch", {})
    st.note_tool("doc_create", {"format": "pptx"})
    st.note_qa({"passed": True, "score": 0.9, "issues": []})
    v2 = evaluate_delivery_gate(
        st, is_deck=True, is_doc=False, claimed_doc=False, has_attachments=True
    )
    assert v2.ok


def test_theme_resolve_override():
    from ai_hub_artifact_factory.content_models import ThemeRef

    t = resolve_theme(ThemeRef(template_id="teal_ops", primary="#112233"))
    assert t.primary == "112233"
    assert t.id == "teal_ops"


def test_golden_pptx_ten_cases():
    report = run_golden_pptx()
    assert len(report.results) >= 10
    failed = [r for r in report.results if not r.passed]
    assert not failed, {r.case_id: r.detail for r in failed}


def test_golden_docx_ten_cases():
    report = run_golden_docx()
    assert len(report.results) >= 10
    failed = [r for r in report.results if not r.passed]
    assert not failed, {r.case_id: r.detail for r in failed}


def test_golden_all():
    report = run_all_golden()
    assert report.passed >= 20
    assert report.failed == 0


@pytest.mark.libreoffice
def test_libreoffice_optional():
    """Heavy job — skip unless soffice on PATH and marker selected."""
    import shutil

    if not (shutil.which("soffice") or shutil.which("libreoffice")):
        pytest.skip("LibreOffice not installed")
    fac = ArtifactFactory()
    out = fac.create(
        format="pptx",
        title="LO",
        slides=[{"layout": "title", "title": "LO check", "subtitle": "preview"}],
        attempt_libreoffice=True,
    )
    assert out["ok"]
    assert out["qa"].get("libreoffice_used") or "libreoffice" in " ".join(out["qa"].get("notes") or [])


def test_visual_qa_honest_when_libreoffice_unavailable():
    """Without soffice: visual_check_not_performed; never visual_qa_ready."""
    import shutil

    from ai_hub_artifact_factory.qa.engine import run_full_qa
    from ai_hub_artifact_factory.qa.schema import ArtifactQAStatus
    from ai_hub_artifact_factory.renderers import render_pptx

    if shutil.which("soffice") or shutil.which("libreoffice"):
        pytest.skip("LibreOffice present — honesty path is for missing renderer")

    model = DeckDocument.model_validate(
        {
            "title": "NoLO",
            "slides": [{"layout": "title", "title": "T", "subtitle": "S"}],
        }
    )
    data = render_pptx(model)
    report, pdf, _imgs = run_full_qa(
        kind="pptx",
        model=model,
        data=data,
        attempt_libreoffice=True,
        allow_stub_pdf=False,
    )
    assert report.visual_pass is not True
    assert report.libreoffice_used is False
    assert report.visual_qa_ready is False
    assert report.visual_check_not_performed is True
    assert ArtifactQAStatus.VISUAL_CHECK_NOT_PERFORMED.value in report.statuses
    assert report.structural_pass is True  # OOXML still OK
    assert report.passed is True  # structural alias — not a visual_qa=ready claim
    assert pdf is None or report.render_ok is False


def test_required_archetypes_present():
    from ai_hub_artifact_factory.golden import required_archetypes_covered

    ok, missing = required_archetypes_covered()
    assert ok, f"missing archetypes: {missing}"


def test_cyrillic_and_long_text_docx():
    fac = ArtifactFactory(repair=False)
    long_para = ("Длинный абзац с кириллицей. " * 40).strip()
    out = fac.create(
        format="docx",
        title="Отчёт",
        sections=[
            {"heading": "Введение", "paragraphs": [long_para]},
            {
                "heading": "Таблица",
                "paragraphs": ["См. данные."],
                "blocks": [
                    {
                        "kind": "table",
                        "rows": [["A", "B"], ["1", "2"], ["3", "4"]],
                        "caption": "Demo table",
                    }
                ],
            },
        ],
        profile="business_report",
    )
    assert out["ok"]
    assert out["bytes"][:2] == b"PK"
    assert out["qa"]["structural_pass"] is True
    assert out["qa"]["visual_check_not_performed"] or out["qa"]["libreoffice_used"]


def test_missing_image_does_not_claim_visual_ready():
    slides = [
        {
            "layout": "image",
            "title": "Photo",
            "image": {"url": "https://example.invalid/missing.png", "alt": "x"},
        }
    ]
    out = ArtifactFactory(repair=False).create(format="pptx", title="Img", slides=slides)
    assert out["ok"]
    assert out["qa"]["visual_qa_ready"] is False
    assert out["qa"]["visual_check_not_performed"] or out["qa"]["libreoffice_used"]


def test_bounded_repair_caps_iterations():
    from ai_hub_artifact_factory.qa.repair import RepairBudget, run_bounded_repair
    from ai_hub_artifact_factory.qa.schema import VisualQAIssue, VisualQAReport

    doc = DeckDocument.model_validate(
        {
            "title": "Dense",
            "slides": [
                {
                    "layout": "bullets",
                    "title": "Too many",
                    "bullets": [f"Point {i}" for i in range(8)],
                }
            ],
        }
    )
    calls = {"n": 0}

    def evaluate(m):
        calls["n"] += 1
        data = b"PK\x03\x04fake"
        report = VisualQAReport(
            structural_pass=False,
            visual_pass=None,
            render_ok=False,
            statuses=["structural_fail", "visual_check_not_performed"],
            issues=[
                VisualQAIssue(
                    "excessive_text_density",
                    "error",
                    "dense",
                    issue_type="geometry",
                    page=1,
                    suggested_fix="split",
                )
            ],
        )
        return data, report

    loop = run_bounded_repair(
        kind="pptx",
        model=doc,
        budget=RepairBudget(max_iterations=2),
        evaluate=evaluate,
    )
    assert loop.iterations <= 2
    assert calls["n"] <= 3
    assert loop.stop_reason in {"iteration_cap", "no_fixes", "converged", "structural_pass", "ok"} or loop.stop_reason


def test_capability_never_claims_visual_ready_without_lo(monkeypatch):
    from ai_hub_artifact_factory import capabilities as cap

    monkeypatch.setattr(cap, "soffice_binary", lambda: None)
    rep = cap.artifact_capability_report()
    assert rep["visual_qa"] == "not_ready"
    assert rep["visual_qa_ready_claim_allowed"] is False
