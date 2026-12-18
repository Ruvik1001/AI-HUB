"""Final delivery package: editable + PDF + QA + provenance."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def build_provenance(
    *,
    format: str,
    theme_id: str | None,
    template_digest: str | None = None,
    render_image_digest: str | None = None,
    model_version: str | None = None,
    prompt_id: str | None = None,
    sources: list[dict[str, Any]] | None = None,
    fact_bank_ids: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "format": format,
        "theme_id": theme_id,
        "template_digest": template_digest,
        "render_image_digest": render_image_digest or _env_image_digest(),
        "model_version": model_version,
        "prompt_id": prompt_id,
        "sources": sources or [],
        "fact_bank_ids": fact_bank_ids or [],
        "auto_merge": False,
        "notes": "Editable OOXML is source of truth; PDF is preview only.",
    }


def _env_image_digest() -> str | None:
    import os

    return os.getenv("AIHUB_IMAGE_ARTIFACT") or os.getenv("AIHUB_ARTIFACT_LO_IMAGE")


def bytes_digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def assemble_package(
    *,
    primary_bytes: bytes,
    filename: str,
    content_type: str,
    qa: dict[str, Any],
    markdown: str | None = None,
    pdf_bytes: bytes | None = None,
    provenance: dict[str, Any] | None = None,
    repair_log: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """In-memory package descriptor (caller persists via delivery.deliver)."""
    qa_out = dict(qa)
    if qa_out.get("visual_check_not_performed") and qa_out.get("visual_qa_ready"):
        # Invariant: never both
        qa_out["visual_qa_ready"] = False
    parts = {
        "editable": {
            "filename": filename,
            "content_type": content_type,
            "sha256": bytes_digest(primary_bytes),
            "size": len(primary_bytes),
        },
        "qa_report": qa_out,
        "provenance": provenance or {},
        "repair_log": repair_log or [],
    }
    if pdf_bytes:
        parts["pdf_preview"] = {
            "filename": filename.rsplit(".", 1)[0] + ".preview.pdf",
            "content_type": "application/pdf",
            "sha256": bytes_digest(pdf_bytes),
            "size": len(pdf_bytes),
        }
    if markdown:
        parts["source_notes_md"] = {
            "filename": filename.rsplit(".", 1)[0] + ".md",
            "sha256": bytes_digest(markdown.encode("utf-8")),
        }
    parts["manifest_json"] = json.dumps(
        {
            "visual_qa_ready": bool(qa_out.get("visual_qa_ready")),
            "visual_check_not_performed": bool(qa_out.get("visual_check_not_performed")),
            "structural_pass": bool(qa_out.get("structural_pass")),
        },
        sort_keys=True,
    )
    return parts
