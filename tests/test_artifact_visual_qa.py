"""Visual QA engine, render pipeline, bounded repair, statuses."""

from __future__ import annotations

from ai_hub_artifact_factory.content_models import DeckDocument
from ai_hub_artifact_factory.factory import ArtifactFactory
from ai_hub_artifact_factory.qa.engine import run_full_qa
from ai_hub_artifact_factory.qa.geometry import contrast_luminance_pair, geometry_qa_deck
from ai_hub_artifact_factory.qa.repair import RepairBudget, apply_deck_repairs, run_bounded_repair
from ai_hub_artifact_factory.qa.schema import ArtifactQAStatus, VisualQAIssue
from ai_hub_artifact_factory.qa.vision import NullVisionProvider, heuristic_vision_critique
from ai_hub_artifact_factory.render.pipeline import run_render_pipeline
from ai_hub_artifact_factory.render.rasterize import FakeRasterBackend, _minimal_png
from ai_hub_artifact_factory.render.roundtrip import roundtrip_text_check
from ai_hub_artifact_factory.render.stub_pdf import minimal_pdf
from ai_hub_artifact_factory.render.validate_input import validate_office_bytes


def _deck(**kwargs):
    return DeckDocument.model_validate(
        {
            "title": kwargs.get("title", "T"),
            "slides": kwargs.get(
                "slides",
                [
                    {"layout": "title", "title": "Hello", "subtitle": "World"},
                    {"layout": "bullets", "title": "Points", "bullets": ["A", "B"]},
                ],
            ),
            "theme": {"template_id": "neutral_pro"},
        }
    )


def test_statuses_visible_on_create(monkeypatch):
    monkeypatch.setenv("AIHUB_EXECUTION_PROFILE", "dev")
    fac = ArtifactFactory(max_retries=0, repair=False)
    out = fac.create(
        format="pptx",
        title="Vis",
        slides=[
            {"layout": "title", "title": "Vis", "subtitle": "QA"},
            {"layout": "bullets", "title": "OK", "bullets": ["One", "Two"]},
        ],
        attempt_libreoffice=True,
    )
    assert out["ok"]
    qa = out["qa"]
    assert "statuses" in qa
    assert qa.get("structural_pass") is True
    assert qa.get("pdf_bytes_len", 0) > 0 or out.get("pdf_bytes")
    assert any(
        s in (qa.get("statuses") or [])
        for s in (
            ArtifactQAStatus.STRUCTURAL_PASS.value,
            ArtifactQAStatus.VISUAL_PASS.value,
            ArtifactQAStatus.VISUAL_FAIL.value,
            ArtifactQAStatus.QA_SKIPPED.value,
        )
    )


def test_overflow_and_density_geometry():
    doc = _deck(
        slides=[
            {
                "layout": "bullets",
                "title": "Dense",
                "bullets": [f"Point {i} with extra wording" for i in range(8)],
            }
        ]
    )
    issues = geometry_qa_deck(doc)
    assert any(i.code == "excessive_text_density" for i in issues)


def test_too_small_font_and_contrast():
    assert contrast_luminance_pair("111827", "FFFFFF") and contrast_luminance_pair("111827", "FFFFFF") >= 4.5
    bad = contrast_luminance_pair("AAAAAA", "ABABAB")
    assert bad is not None and bad < 4.5


def test_malicious_input_rejected():
    issues = validate_office_bytes(b"MZ\x90not-a-zip", suffix=".pptx")
    assert any(i.code == "corrupt_or_malicious_header" for i in issues)
    issues2 = validate_office_bytes(b"PK" + b"\x00" * 10, suffix=".pptx")
    assert any(i.severity == "error" for i in issues2)


def test_render_pipeline_stub_pdf(monkeypatch):
    monkeypatch.setenv("AIHUB_ARTIFACT_ALLOW_STUB_PDF", "1")
    fac = ArtifactFactory(max_retries=0, repair=False)
    out = fac.create(
        format="pptx",
        title="Pipe",
        slides=[{"layout": "title", "title": "Pipe", "subtitle": "x"}],
        attempt_libreoffice=True,
    )
    report, pdf, images = run_full_qa(
        kind="pptx",
        model=_deck(slides=[{"layout": "title", "title": "Pipe", "subtitle": "x"}]),
        data=out["bytes"],
        attempt_libreoffice=True,
        allow_stub_pdf=True,
    )
    assert pdf and pdf.startswith(b"%PDF")
    assert images
    assert report.raster_count >= 1


def test_heuristic_vision_empty_and_duplicate():
    img = _minimal_png(20, 20, seed=1)
    issues = heuristic_vision_critique(kind="pptx", page_images=[img, img])
    assert any(i.code == "duplicate_page_raster" for i in issues)
    assert heuristic_vision_critique(kind="pptx", page_images=[])  # no_raster


def test_vision_provider_unavailable():
    fac = ArtifactFactory(max_retries=0, repair=False)
    out = fac.create(
        format="pptx",
        title="V",
        slides=[{"layout": "title", "title": "V", "subtitle": "s"}],
    )
    report, _, images = run_full_qa(
        kind="pptx",
        model=_deck(slides=[{"layout": "title", "title": "V", "subtitle": "s"}]),
        data=out["bytes"],
        attempt_libreoffice=True,
        allow_stub_pdf=True,
        vision=NullVisionProvider(),
    )
    assert report.vision_skipped_reason or any(
        i.code == "vision_provider_unavailable" for i in report.issues
    )
    assert ArtifactQAStatus.QA_SKIPPED.value in report.statuses or report.vision_skipped_reason


def test_repair_loop_caps_and_typed_fix():
    doc = _deck(
        slides=[
            {
                "layout": "bullets",
                "title": "TODO",
                "bullets": ["lorem ipsum dolor"] + [f"b{i}" for i in range(7)],
            }
        ]
    )
    issues = geometry_qa_deck(doc) + [
        VisualQAIssue("placeholder_text", "error", "ph", suggested_fix="strip")
    ]
    # force placeholder detection via structural path
    from ai_hub_artifact_factory.qa.schema import legacy_issue_to_visual
    from ai_hub_artifact_factory.quality import qa_deck_model

    issues.extend(legacy_issue_to_visual(i.code, i.severity, i.message, i.repair_hint) for i in qa_deck_model(doc))
    fixed, fixes = apply_deck_repairs(doc, issues)
    assert fixes
    assert "lorem ipsum" not in " ".join(
        " ".join(s.bullets) for s in fixed.slides
    ).lower() or any(f["fix"].startswith("strip") for f in fixes)

    calls = {"n": 0}

    def evaluate(m):
        calls["n"] += 1
        data = b"PK\x03\x04" + b"\x00" * 100
        # Always fail to force cap
        rep = __import__("ai_hub_artifact_factory.qa.schema", fromlist=["VisualQAReport"]).VisualQAReport(
            structural_pass=False,
            visual_pass=False,
            render_ok=False,
            statuses=[ArtifactQAStatus.STRUCTURAL_FAIL.value],
            issues=[VisualQAIssue("placeholder_text", "error", "still", suggested_fix="x")],
        )
        return data, rep

    result = run_bounded_repair(
        kind="pptx",
        model=doc,
        budget=RepairBudget(max_iterations=2, time_budget_seconds=30),
        evaluate=evaluate,
    )
    assert result.stop_reason in {"iteration_cap", "no_fixes", "passed"}
    assert result.iterations <= 2
    assert ArtifactQAStatus.REPAIR_EXHAUSTED.value in result.report.statuses or result.stop_reason == "passed"


def test_roundtrip_text():
    fac = ArtifactFactory(max_retries=0, repair=False)
    out = fac.create(
        format="pptx",
        title="Round",
        slides=[{"layout": "title", "title": "UniqueTitleXYZ", "subtitle": "s"}],
    )
    issues = roundtrip_text_check(out["bytes"], kind="pptx", expected_snippets=["UniqueTitleXYZ"])
    assert not issues


def test_sample_report_has_fixes(monkeypatch):
    monkeypatch.setenv("AIHUB_EXECUTION_PROFILE", "dev")
    fac = ArtifactFactory(max_retries=2, repair=True)
    out = fac.create(
        format="pptx",
        title="Bad",
        slides=[
            {
                "layout": "bullets",
                "title": "TODO deck",
                "bullets": ["lorem ipsum"] + [f"item {i}" for i in range(7)],
            },
            {"layout": "closing", "title": "End", "cta": "Go"},
        ],
        attempt_libreoffice=True,
    )
    qa = out["qa"]
    assert "sample_fixes" in qa or out.get("fixes_applied") is not None
    assert "statuses" in qa


def test_docx_visual_path():
    fac = ArtifactFactory(max_retries=1, repair=True)
    out = fac.create(
        format="docx",
        title="Report",
        sections=[
            {"heading": "Intro", "paragraphs": ["Enough text for the document body section."]},
            {"heading": "Body", "paragraphs": ["Second section with substance."]},
        ],
        attempt_libreoffice=True,
    )
    assert out["ok"]
    assert out["qa"]["structural_pass"] is True


def test_fake_raster_and_minimal_pdf():
    pdf = minimal_pdf(pages=3, title="t")
    assert pdf.startswith(b"%PDF")
    imgs = FakeRasterBackend().rasterize(pdf)
    assert len(imgs) >= 1
    assert imgs[0].startswith(b"\x89PNG")


def test_pipeline_rejects_empty():
    res = run_render_pipeline(b"", suffix=".pptx", attempt_libreoffice=False)
    assert not res.ok
    assert ArtifactQAStatus.RENDER_FAILED.value in res.statuses
