"""Compose structural + geometry + render + vision into VisualQAReport."""

from __future__ import annotations

import os

from ai_hub_artifact_factory.content_models import DeckDocument, WordDocument
from ai_hub_artifact_factory.design_system import resolve_theme
from ai_hub_artifact_factory.qa.geometry import (
    geometry_qa_deck,
    geometry_qa_word,
    theme_contrast_issues,
)
from ai_hub_artifact_factory.qa.schema import (
    ArtifactQAStatus,
    VisualQAIssue,
    VisualQAReport,
    legacy_issue_to_visual,
    score_from_issues,
)
from ai_hub_artifact_factory.qa.vision import (
    EVAL_RUBRIC_DECK,
    EVAL_RUBRIC_DOC,
    VisionQAProvider,
    build_safe_brief,
    heuristic_vision_critique,
)
from ai_hub_artifact_factory.quality import (
    qa_deck_model,
    qa_docx_bytes,
    qa_pptx_bytes,
    qa_word_model,
)
from ai_hub_artifact_factory.render.pipeline import run_render_pipeline
from ai_hub_artifact_factory.render.roundtrip import roundtrip_text_check
from ai_hub_artifact_factory.render.stub_pdf import minimal_pdf


def run_full_qa(
    *,
    kind: str,
    model: DeckDocument | WordDocument | None,
    data: bytes,
    attempt_libreoffice: bool = False,
    vision: VisionQAProvider | None = None,
    allow_stub_pdf: bool | None = None,
    retain_renders: bool = False,
) -> tuple[VisualQAReport, bytes | None, list[bytes]]:
    """Returns (report, pdf_bytes, page_images)."""
    issues: list[VisualQAIssue] = []
    notes: list[str] = []
    statuses: list[str] = []

    # --- structural (model + OOXML) ---
    if kind == "pptx":
        if isinstance(model, DeckDocument):
            for i in qa_deck_model(model):
                issues.append(legacy_issue_to_visual(i.code, i.severity, i.message, i.repair_hint))
            issues.extend(geometry_qa_deck(model, data))
            issues.extend(theme_contrast_issues(resolve_theme(model.theme)))
        for i in qa_pptx_bytes(data):
            issues.append(legacy_issue_to_visual(i.code, i.severity, i.message, i.repair_hint))
    elif kind in {"docx", "gost_docx"}:
        if isinstance(model, WordDocument):
            for i in qa_word_model(model):
                issues.append(legacy_issue_to_visual(i.code, i.severity, i.message, i.repair_hint))
            issues.extend(geometry_qa_word(model, data))
        for i in qa_docx_bytes(data):
            issues.append(legacy_issue_to_visual(i.code, i.severity, i.message, i.repair_hint))
    else:
        notes.append(f"structural_qa_skipped_for:{kind}")
        statuses.append(ArtifactQAStatus.QA_SKIPPED.value)

    structural_ok, _ = score_from_issues([i for i in issues if i.issue_type in {"structural", "geometry", "format"}])
    # Prefer: no structural/format errors
    structural_ok = not any(
        i.severity == "error" and i.issue_type in {"structural", "format", "geometry"} for i in issues
    )
    statuses.append(
        ArtifactQAStatus.STRUCTURAL_PASS.value
        if structural_ok
        else ArtifactQAStatus.STRUCTURAL_FAIL.value
    )

    # Round-trip snippets
    snippets: list[str] = []
    if isinstance(model, DeckDocument) and model.slides:
        snippets = [model.slides[0].title[:40]]
    elif isinstance(model, WordDocument):
        snippets = [model.title[:40]]
    if snippets:
        issues.extend(roundtrip_text_check(data, kind="pptx" if kind == "pptx" else "docx", expected_snippets=snippets))

    # --- render pipeline ---
    suf = ".pptx" if kind == "pptx" else ".docx"
    stub_allowed = (
        allow_stub_pdf
        if allow_stub_pdf is not None
        else os.getenv("AIHUB_ARTIFACT_ALLOW_STUB_PDF", "").lower() in {"1", "true", "yes"}
    )
    pipe = run_render_pipeline(
        data,
        suffix=suf,
        attempt_libreoffice=attempt_libreoffice,
        retain_workspace=retain_renders,
        use_fake_raster=True if stub_allowed else None,
    )
    issues.extend(pipe.issues)
    notes.extend(pipe.notes)
    statuses.extend(pipe.statuses)
    pdf_bytes = pipe.pdf_bytes
    images = list(pipe.page_images)

    stub_used = False
    if not pdf_bytes and stub_allowed and attempt_libreoffice:
        n_pages = len(model.slides) if isinstance(model, DeckDocument) else max(1, len(getattr(model, "sections", []) or []) or 1)
        pdf_bytes = minimal_pdf(pages=n_pages, title=(getattr(model, "title", None) or "artifact")[:40])
        from ai_hub_artifact_factory.render.rasterize import FakeRasterBackend

        images = FakeRasterBackend().rasterize(pdf_bytes)
        notes.append("stub_pdf_for_ci")
        notes.append("visual_check_not_performed")
        statuses.append(ArtifactQAStatus.QA_SKIPPED.value)
        statuses.append(ArtifactQAStatus.VISUAL_CHECK_NOT_PERFORMED.value)
        stub_used = True
        pipe_ok = True
        lo_used = False
    else:
        pipe_ok = pipe.ok
        lo_used = pipe.libreoffice_used

    render_ok = bool(pdf_bytes) and pipe_ok
    if not render_ok and attempt_libreoffice and not stub_allowed:
        if ArtifactQAStatus.RENDER_FAILED.value not in statuses:
            statuses.append(ArtifactQAStatus.RENDER_FAILED.value)
        if ArtifactQAStatus.VISUAL_CHECK_NOT_PERFORMED.value not in statuses:
            statuses.append(ArtifactQAStatus.VISUAL_CHECK_NOT_PERFORMED.value)
            notes.append("visual_check_not_performed")

    # --- vision (advisory; never sole gate; never upgrades stub to visual_qa_ready) ---
    vision_used = False
    vision_skip: str | None = None
    visual_pass: bool | None = None

    if not lo_used:
        # Real LibreOffice (or pinned LO container) required for visual_qa=ready
        if ArtifactQAStatus.VISUAL_CHECK_NOT_PERFORMED.value not in statuses:
            statuses.append(ArtifactQAStatus.VISUAL_CHECK_NOT_PERFORMED.value)
            notes.append("visual_check_not_performed")
        visual_pass = None
        if not images:
            vision_skip = "no_page_images"
        elif stub_used:
            vision_skip = "stub_pdf_not_visual_ready"
            # Heuristics may still run as advisory on fake rasters
            issues.extend(heuristic_vision_critique(kind=kind, page_images=images, notes=notes))
            notes.append("vision_heuristic_advisory_only")
        else:
            vision_skip = "libreoffice_not_used"
    elif not images:
        vision_skip = "no_page_images"
        statuses.append(ArtifactQAStatus.QA_SKIPPED.value)
        statuses.append(ArtifactQAStatus.VISUAL_CHECK_NOT_PERFORMED.value)
        visual_pass = None
    else:
        # Always run heuristic layer on rasters
        issues.extend(heuristic_vision_critique(kind=kind, page_images=images, notes=notes))
        provider = vision
        if provider is None:
            vision_skip = "no_vision_provider"
            notes.append("vision_heuristic_only")
        else:
            try:
                titles = []
                if isinstance(model, DeckDocument):
                    titles = [s.title for s in model.slides]
                elif isinstance(model, WordDocument):
                    titles = [s.heading for s in model.sections] or [model.title]
                brief = build_safe_brief(
                    title=getattr(model, "title", "") or "artifact",
                    kind=kind,
                    slide_or_section_titles=titles,
                )
                rubric = EVAL_RUBRIC_DECK if kind == "pptx" else EVAL_RUBRIC_DOC
                v_issues = provider.critique(
                    kind=kind, brief=brief, page_images=images, rubric=rubric
                )
                issues.extend(v_issues)
                vision_used = True
            except Exception as exc:  # noqa: BLE001
                vision_skip = f"vision_unavailable:{type(exc).__name__}"
                statuses.append(ArtifactQAStatus.QA_SKIPPED.value)
                notes.append(vision_skip)
                issues.append(
                    VisualQAIssue(
                        "vision_provider_unavailable",
                        "warning",
                        f"Vision QA skipped: {exc}"[:200],
                        issue_type="vision",
                        suggested_fix="Configure vision provider or accept heuristic-only",
                        confidence=1.0,
                    )
                )

        # Visual pass: geometry (+ advisory vision) — requires real LO render
        visual_errors = [
            i
            for i in issues
            if i.severity == "error" and i.issue_type in {"geometry", "vision", "format"}
        ]
        visual_pass = len(visual_errors) == 0 and render_ok
        statuses.append(
            ArtifactQAStatus.VISUAL_PASS.value if visual_pass else ArtifactQAStatus.VISUAL_FAIL.value
        )

    _, score = score_from_issues(issues)
    if structural_ok:
        score = max(score, 0.55)
    report = VisualQAReport(
        structural_pass=structural_ok,
        visual_pass=visual_pass,
        render_ok=render_ok,
        statuses=list(dict.fromkeys(statuses)),
        score=score,
        issues=issues,
        page_count=len(images) or (len(model.slides) if isinstance(model, DeckDocument) else 0),
        raster_count=len(images),
        pdf_bytes_len=len(pdf_bytes or b""),
        libreoffice_used=lo_used,
        vision_used=vision_used,
        vision_skipped_reason=vision_skip,
        notes=notes,
        sample_fixes=[
            {"code": i.code, "fix": i.suggested_fix or i.repair_hint}
            for i in issues
            if (i.suggested_fix or i.repair_hint) and i.severity == "error"
        ][:12],
    )
    return report, pdf_bytes, images
