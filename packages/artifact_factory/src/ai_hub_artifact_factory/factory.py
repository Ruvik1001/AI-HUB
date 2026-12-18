"""Artifact Factory facade — validate → render → QA → (optional repair loop hint)."""

from __future__ import annotations

import os
from typing import Any, Callable

from pydantic import ValidationError

from ai_hub_artifact_factory.content_models import DeckDocument, DocProfile, WordDocument
from ai_hub_artifact_factory.quality import run_qa, try_libreoffice_pdf
from ai_hub_artifact_factory.renderers import (
    render_docx,
    render_html,
    render_markdown_from_deck,
    render_markdown_from_word,
    render_pptx,
)

LoadImage = Callable[[str | None, str | None], bytes | None]


class ArtifactFactory:
    def __init__(self, *, load_image: LoadImage | None = None, max_retries: int = 2):
        self.load_image = load_image
        self.max_retries = max_retries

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

        try:
            if fmt == "pptx":
                return self._pptx(title, slides or [], theme, lo)
            if fmt in {"docx", "gost_docx"}:
                prof = profile or ("gost_oriented" if fmt == "gost_docx" else "general")
                return self._docx(title, sections or [], content, meta, prof, lo, fmt)
            if fmt == "html":
                data = render_html(title, content or "")
                return {
                    "ok": True,
                    "format": "html",
                    "bytes": data,
                    "content_type": "text/html",
                    "ext": "html",
                    "qa": {"passed": True, "score": 1.0, "issues": [], "notes": ["html_passthrough"]},
                    "markdown": None,
                }
            # md / txt
            text = content if content is not None else f"# {title}\n"
            if fmt == "md" and title and not text.lstrip().startswith("#"):
                text = f"# {title}\n\n{text}"
            return {
                "ok": True,
                "format": fmt,
                "bytes": text.encode("utf-8"),
                "content_type": "text/markdown" if fmt == "md" else "text/plain",
                "ext": fmt,
                "qa": {"passed": True, "score": 1.0, "issues": [], "notes": ["text_passthrough"]},
                "markdown": text if fmt == "md" else None,
            }
        except ValidationError as exc:
            return {
                "ok": False,
                "error": "content_validation_failed",
                "details": exc.errors(),
                "repair_hints": [
                    "Fix typed content fields (layout, max lengths, unknown keys forbidden)"
                ],
            }
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": f"render_failed:{exc}"}

    def _pptx(self, title: str, slides: list, theme: dict | None, lo: bool) -> dict[str, Any]:
        theme_payload = dict(theme or {})
        # map logo_file_id into ThemeRef.logo
        if theme_payload.get("logo_file_id") and "logo" not in theme_payload:
            theme_payload["logo"] = {"file_id": theme_payload.pop("logo_file_id")}
        doc = DeckDocument.model_validate(
            {"title": title, "slides": slides, "theme": theme_payload or {"template_id": "neutral_pro"}}
        )
        data = render_pptx(doc, load_image=self.load_image)
        report = run_qa(kind="pptx", model=doc, data=data, attempt_libreoffice=lo)
        pdf_bytes = None
        if lo and report.libreoffice_used:
            pdf_bytes, _ = try_libreoffice_pdf(data, suffix=".pptx")
        md = render_markdown_from_deck(doc)
        return {
            "ok": True,
            "format": "pptx",
            "bytes": data,
            "content_type": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "ext": "pptx",
            "qa": report.to_dict(),
            "markdown": md,
            "pdf_bytes": pdf_bytes,
            "model_summary": {"slide_count": len(doc.slides), "theme": doc.theme.template_id},
            "repair_hints": [i.repair_hint for i in report.issues if i.repair_hint],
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
        data = render_docx(doc, load_image=self.load_image)
        report = run_qa(kind="docx", model=doc, data=data, attempt_libreoffice=lo)
        pdf_bytes = None
        if lo and report.libreoffice_used:
            pdf_bytes, _ = try_libreoffice_pdf(data, suffix=".docx")
        md = render_markdown_from_word(doc)
        return {
            "ok": True,
            "format": "docx",
            "bytes": data,
            "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "ext": "docx",
            "qa": report.to_dict(),
            "markdown": md,
            "pdf_bytes": pdf_bytes,
            "model_summary": {"profile": doc.profile.value, "sections": len(doc.sections)},
            "repair_hints": [i.repair_hint for i in report.issues if i.repair_hint],
            "gost_compliance_claimed": False,
        }


def create_artifact(**kwargs: Any) -> dict[str, Any]:
    return ArtifactFactory(load_image=kwargs.pop("load_image", None)).create(**kwargs)
