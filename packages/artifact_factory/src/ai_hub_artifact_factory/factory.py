"""Artifact Factory facade — content model → renderer → visual QA → bounded repair."""

from __future__ import annotations

import os
import time
from typing import Any, Callable

from pydantic import ValidationError

from ai_hub_artifact_factory.content_models import DeckDocument, DocProfile, WordDocument
from ai_hub_artifact_factory.package import assemble_package, build_provenance
from ai_hub_artifact_factory.qa.engine import run_full_qa
from ai_hub_artifact_factory.qa.repair import RepairBudget, run_bounded_repair
from ai_hub_artifact_factory.qa.schema import ArtifactQAStatus
from ai_hub_artifact_factory.quality import try_libreoffice_pdf
from ai_hub_artifact_factory.renderers import (
    render_docx,
    render_html,
    render_markdown_from_deck,
    render_markdown_from_word,
    render_pptx,
)

LoadImage = Callable[[str | None, str | None], bytes | None]


def _stub_pdf_allowed() -> bool:
    """CI/dev may stub PDF when LibreOffice missing; production must opt in explicitly."""
    if os.getenv("AIHUB_ARTIFACT_ALLOW_STUB_PDF", "").lower() in {"0", "false", "no"}:
        return False
    if os.getenv("AIHUB_ARTIFACT_ALLOW_STUB_PDF", "").lower() in {"1", "true", "yes"}:
        return True
    return os.getenv("AIHUB_EXECUTION_PROFILE", "dev").lower() not in {"production", "prod"}


class ArtifactFactory:
    def __init__(
        self,
        *,
        load_image: LoadImage | None = None,
        max_retries: int = 2,
        repair: bool = True,
    ):
        self.load_image = load_image
        self.max_retries = max_retries
        self.repair = repair

    def create(
        self,
        *,
        format: str,
        title: str = "Document",
        content: str | None = None,
        slides: list | None = None,
        theme: dict | None = None,
        meta: dict | None = None,
        sections: list | None = None,
        profile: str | None = None,
        attempt_libreoffice: bool | None = None,
        run_repair: bool | None = None,
    ) -> dict[str, Any]:
        fmt = (format or "md").lower().strip().lstrip(".")
        use_legacy = os.getenv("AIHUB_ARTIFACT_LEGACY", "").lower() in {"1", "true", "yes"}
        if use_legacy:
            return {"ok": False, "error": "legacy_path_delegated", "delegate_legacy": True}

        lo = (
            attempt_libreoffice
            if attempt_libreoffice is not None
            else os.getenv("AIHUB_ARTIFACT_LIBREOFFICE", "").lower() in {"1", "true", "yes"}
        )
        do_repair = self.repair if run_repair is None else run_repair
        t0 = time.perf_counter()

        def _finish(result: dict[str, Any]) -> dict[str, Any]:
            try:
                from ai_hub_core.observability.metrics import record_artifact

                latency_ms = (time.perf_counter() - t0) * 1000
                record_artifact(
                    outcome="success" if result.get("ok") else "fail",
                    latency_ms=latency_ms,
                )
            except Exception:  # noqa: BLE001
                pass
            return result

        try:
            if fmt == "pptx":
                return _finish(self._pptx(title, slides or [], theme, lo, do_repair))
            if fmt in {"docx", "gost_docx"}:
                prof = profile or ("gost_oriented" if fmt == "gost_docx" else "general")
                return _finish(self._docx(title, sections or [], content, meta, prof, lo, fmt, do_repair))
            if fmt == "html":
                data = render_html(title, content or "")
                return _finish(
                    {
                        "ok": True,
                        "format": "html",
                        "bytes": data,
                        "content_type": "text/html",
                        "ext": "html",
                        "qa": {
                            "passed": True,
                            "structural_pass": True,
                            "visual_pass": None,
                            "render_ok": True,
                            "statuses": [ArtifactQAStatus.QA_SKIPPED.value],
                            "score": 1.0,
                            "issues": [],
                            "notes": ["html_passthrough"],
                        },
                        "markdown": None,
                    }
                )
            text = content if content is not None else f"# {title}\n"
            if fmt == "md" and title and not text.lstrip().startswith("#"):
                text = f"# {title}\n\n{text}"
            return _finish(
                {
                    "ok": True,
                    "format": fmt,
                    "bytes": text.encode("utf-8"),
                    "content_type": "text/markdown" if fmt == "md" else "text/plain",
                    "ext": fmt,
                    "qa": {
                        "passed": True,
                        "structural_pass": True,
                        "visual_pass": None,
                        "render_ok": True,
                        "statuses": [ArtifactQAStatus.QA_SKIPPED.value],
                        "score": 1.0,
                        "issues": [],
                        "notes": ["text_passthrough"],
                    },
                    "markdown": text if fmt == "md" else None,
                }
            )
        except ValidationError as exc:
            return _finish(
                {
                    "ok": False,
                    "error": "content_validation_failed",
                    "details": exc.errors(),
                    "repair_hints": [
                        "Fix typed content fields (layout, max lengths, unknown keys forbidden)"
                    ],
                }
            )
        except Exception as exc:  # noqa: BLE001
            return _finish(
                {
                    "ok": False,
                    "error": f"render_failed:{exc}",
                    "qa": {
                        "passed": False,
                        "structural_pass": False,
                        "visual_pass": None,
                        "render_ok": False,
                        "statuses": [ArtifactQAStatus.RENDER_FAILED.value],
                        "issues": [],
                        "notes": [str(exc)[:200]],
                    },
                }
            )

    def _evaluate_pptx(self, doc: DeckDocument, lo: bool):
        data = render_pptx(doc, load_image=self.load_image)
        stub = _stub_pdf_allowed()
        report, pdf, images = run_full_qa(
            kind="pptx",
            model=doc,
            data=data,
            attempt_libreoffice=lo or stub,
            allow_stub_pdf=stub,
        )
        return data, report, pdf, images

    def _pptx(
        self, title: str, slides: list, theme: dict | None, lo: bool, do_repair: bool
    ) -> dict[str, Any]:
        theme_payload = dict(theme or {})
        if theme_payload.get("logo_file_id") and "logo" not in theme_payload:
            theme_payload["logo"] = {"file_id": theme_payload.pop("logo_file_id")}
        doc = DeckDocument.model_validate(
            {"title": title, "slides": slides, "theme": theme_payload or {"template_id": "neutral_pro"}}
        )

        def evaluate(m: DeckDocument | WordDocument):
            assert isinstance(m, DeckDocument)
            data, report, pdf, _images = self._evaluate_pptx(m, lo)
            self._last_pdf = pdf
            return data, report

        if do_repair and self.max_retries > 0:
            loop = run_bounded_repair(
                kind="pptx",
                model=doc,
                budget=RepairBudget(max_iterations=self.max_retries),
                evaluate=evaluate,
            )
            data, report = loop.office_bytes, loop.report
            doc = loop.model  # type: ignore[assignment]
            repair_meta = {
                "repair_iterations": loop.iterations,
                "repair_stop": loop.stop_reason,
                "fixes_applied": loop.fixes_applied[:20],
            }
        else:
            data, report, pdf, _ = self._evaluate_pptx(doc, lo)
            self._last_pdf = pdf
            repair_meta = {"repair_iterations": 0, "repair_stop": "disabled"}

        pdf_bytes = getattr(self, "_last_pdf", None)
        if lo and report.libreoffice_used and not pdf_bytes:
            pdf_bytes, _ = try_libreoffice_pdf(data, suffix=".pptx")
        md = render_markdown_from_deck(doc if isinstance(doc, DeckDocument) else DeckDocument.model_validate({"title": title, "slides": slides}))
        theme_id = doc.theme.template_id if isinstance(doc, DeckDocument) else None
        qa_dict = report.to_dict()
        prov = build_provenance(format="pptx", theme_id=theme_id)
        package = assemble_package(
            primary_bytes=data,
            filename="deck.pptx",
            content_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            qa=qa_dict,
            markdown=md,
            pdf_bytes=pdf_bytes,
            provenance=prov,
            repair_log=[{"fix": f} for f in (repair_meta.get("fixes_applied") or [])],
        )
        # ok means OOXML produced; visual_qa_ready is separate (never silent)
        return {
            "ok": True,
            "format": "pptx",
            "bytes": data,
            "content_type": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "ext": "pptx",
            "qa": qa_dict,
            "markdown": md,
            "pdf_bytes": pdf_bytes,
            "provenance": prov,
            "package": package,
            "model_summary": {
                "slide_count": len(doc.slides) if isinstance(doc, DeckDocument) else len(slides),
                "theme": theme_id,
            },
            "repair_hints": [i.suggested_fix or i.repair_hint for i in report.issues if i.suggested_fix or i.repair_hint],
            **repair_meta,
        }

    def _docx(
        self,
        title: str,
        sections: list,
        content: str | None,
        meta: dict | None,
        profile: str,
        lo: bool,
        fmt: str,
        do_repair: bool,
    ) -> dict[str, Any]:
        try:
            prof = DocProfile(profile)
        except ValueError:
            prof = DocProfile.GENERAL
        meta_s = {str(k): str(v) for k, v in (meta or {}).items()}
        doc = WordDocument.model_validate(
            {
                "title": title,
                "profile": prof,
                "sections": sections,
                "content": content,
                "meta": meta_s,
                "subtitle": meta_s.get("subtitle"),
                "include_toc": prof in {DocProfile.TECHNICAL_SPEC, DocProfile.BUSINESS_REPORT},
            }
        )

        stub = _stub_pdf_allowed()

        def evaluate(m: DeckDocument | WordDocument):
            assert isinstance(m, WordDocument)
            data = render_docx(m, load_image=self.load_image)
            report, pdf, _ = run_full_qa(
                kind="docx",
                model=m,
                data=data,
                attempt_libreoffice=lo or stub,
                allow_stub_pdf=stub,
            )
            self._last_pdf = pdf
            return data, report

        if do_repair and self.max_retries > 0:
            loop = run_bounded_repair(
                kind="docx",
                model=doc,
                budget=RepairBudget(max_iterations=self.max_retries),
                evaluate=evaluate,
            )
            data, report = loop.office_bytes, loop.report
            doc = loop.model  # type: ignore[assignment]
            repair_meta = {
                "repair_iterations": loop.iterations,
                "repair_stop": loop.stop_reason,
                "fixes_applied": loop.fixes_applied[:20],
            }
        else:
            data, report = evaluate(doc)
            repair_meta = {"repair_iterations": 0, "repair_stop": "disabled"}

        pdf_bytes = getattr(self, "_last_pdf", None)
        md = render_markdown_from_word(doc if isinstance(doc, WordDocument) else WordDocument.model_validate({"title": title}))
        qa_dict = report.to_dict()
        prov = build_provenance(format="docx", theme_id=None)
        package = assemble_package(
            primary_bytes=data,
            filename="document.docx",
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            qa=qa_dict,
            markdown=md,
            pdf_bytes=pdf_bytes,
            provenance=prov,
            repair_log=[{"fix": f} for f in (repair_meta.get("fixes_applied") or [])],
        )
        return {
            "ok": True,
            "format": "docx",
            "bytes": data,
            "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "ext": "docx",
            "qa": qa_dict,
            "markdown": md,
            "pdf_bytes": pdf_bytes,
            "provenance": prov,
            "package": package,
            "model_summary": {
                "profile": doc.profile.value if isinstance(doc, WordDocument) else profile,
                "sections": len(doc.sections) if isinstance(doc, WordDocument) else len(sections),
            },
            "repair_hints": [i.suggested_fix or i.repair_hint for i in report.issues if i.suggested_fix or i.repair_hint],
            "gost_compliance_claimed": False,
            **repair_meta,
        }


def create_artifact(**kwargs: Any) -> dict[str, Any]:
    load_image = kwargs.pop("load_image", None)
    return ArtifactFactory(load_image=load_image).create(**kwargs)
