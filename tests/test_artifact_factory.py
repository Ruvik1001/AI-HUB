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
    assert out["qa"]["passed"] is True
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
    """Without soffice and without stub PDF: do not claim visual_pass=True."""
    import shutil

    from ai_hub_artifact_factory.qa.engine import run_full_qa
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
    assert report.passed is False  # overall deliverable cannot claim pass without visual
    assert pdf is None or report.render_ok is False
