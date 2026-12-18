"""Deterministic render pipeline in an isolated temp workspace."""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ai_hub_artifact_factory.qa.schema import ArtifactQAStatus, VisualQAIssue
from ai_hub_artifact_factory.render.libreoffice import convert_to_pdf
from ai_hub_artifact_factory.render.rasterize import FakeRasterBackend, get_raster_backend
from ai_hub_artifact_factory.render.validate_input import validate_office_bytes


@dataclass
class RenderPipelineResult:
    ok: bool
    office_bytes: bytes
    pdf_bytes: bytes | None = None
    page_images: list[bytes] = field(default_factory=list)
    issues: list[VisualQAIssue] = field(default_factory=list)
    statuses: list[str] = field(default_factory=list)
    libreoffice_used: bool = False
    workspace_kept: str | None = None
    duration_ms: int = 0
    notes: list[str] = field(default_factory=list)

    def to_meta(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "pdf_bytes_len": len(self.pdf_bytes or b""),
            "raster_count": len(self.page_images),
            "libreoffice_used": self.libreoffice_used,
            "statuses": self.statuses,
            "duration_ms": self.duration_ms,
            "notes": self.notes,
            "workspace_kept": self.workspace_kept,
        }


def run_render_pipeline(
    office_bytes: bytes,
    *,
    suffix: str,
    attempt_libreoffice: bool = True,
    retain_workspace: bool = False,
    use_fake_raster: bool | None = None,
    memory_limit_hint_mb: int = 512,
) -> RenderPipelineResult:
    """Validate → temp workspace → PDF → raster → cleanup (unless retain)."""
    t0 = time.perf_counter()
    issues = validate_office_bytes(office_bytes, suffix=suffix)
    if any(i.severity == "error" for i in issues):
        return RenderPipelineResult(
            ok=False,
            office_bytes=office_bytes,
            issues=issues,
            statuses=[ArtifactQAStatus.RENDER_FAILED.value],
            duration_ms=int((time.perf_counter() - t0) * 1000),
            notes=["input_validation_failed"],
        )

    retain = retain_workspace or os.getenv("AIHUB_ARTIFACT_RETAIN_RENDERS", "").lower() in {
        "1",
        "true",
        "yes",
    }
    tmp_root = Path(tempfile.mkdtemp(prefix="aihub-art-render-"))
    notes = [f"memory_limit_hint_mb={memory_limit_hint_mb}"]
    pdf_bytes: bytes | None = None
    images: list[bytes] = []
    lo_used = False
    statuses: list[str] = []

    try:
        src = tmp_root / f"artifact{suffix if suffix.startswith('.') else '.' + suffix}"
        src.write_bytes(office_bytes)

        if attempt_libreoffice:
            pdf_bytes, err = convert_to_pdf(office_bytes, suffix=suffix)
            if pdf_bytes:
                lo_used = True
                (tmp_root / "artifact.pdf").write_bytes(pdf_bytes)
                notes.append("pdf_ok")
                # Rasterize
                fake = (
                    use_fake_raster
                    if use_fake_raster is not None
                    else os.getenv("AIHUB_ARTIFACT_FAKE_RASTER", "").lower() in {"1", "true", "yes"}
                )
                backend = FakeRasterBackend() if fake else get_raster_backend(prefer_real=True)
                try:
                    images = backend.rasterize(pdf_bytes)
                    for i, img in enumerate(images):
                        (tmp_root / f"page_{i + 1:02d}.png").write_bytes(img)
                    notes.append(f"raster_pages={len(images)}")
                except Exception as exc:  # noqa: BLE001
                    issues.append(
                        VisualQAIssue(
                            "rasterize_failed",
                            "error",
                            f"Rasterization failed: {exc}"[:200],
                            issue_type="format",
                            suggested_fix="Install pypdfium2 or use fake raster in CI",
                            confidence=0.9,
                        )
                    )
                    statuses.append(ArtifactQAStatus.RENDER_FAILED.value)
                    notes.append(f"raster_error:{type(exc).__name__}")
            else:
                notes.append(err or "pdf_failed")
                if err == "libreoffice_not_installed":
                    statuses.append(ArtifactQAStatus.QA_SKIPPED.value)
                    issues.append(
                        VisualQAIssue(
                            "render_skipped_no_libreoffice",
                            "warning",
                            "LibreOffice not available — PDF/visual render skipped",
                            issue_type="format",
                            suggested_fix="Install soffice or set AIHUB_ARTIFACT_FAKE_RASTER with test PDF stub",
                            confidence=1.0,
                        )
                    )
                elif err == "libreoffice_timeout":
                    statuses.append(ArtifactQAStatus.RENDER_FAILED.value)
                    issues.append(
                        VisualQAIssue(
                            "render_timeout",
                            "error",
                            "LibreOffice conversion timed out",
                            issue_type="format",
                            suggested_fix="Simplify artifact or raise AIHUB_ARTIFACT_LO_TIMEOUT",
                            confidence=1.0,
                        )
                    )
                else:
                    statuses.append(ArtifactQAStatus.RENDER_FAILED.value)
                    issues.append(
                        VisualQAIssue(
                            "render_failed",
                            "error",
                            f"PDF conversion failed: {err}",
                            issue_type="format",
                            suggested_fix="See renderer runbook",
                            confidence=1.0,
                        )
                    )
        else:
            notes.append("libreoffice_not_requested")
            statuses.append(ArtifactQAStatus.QA_SKIPPED.value)

        ok = bool(pdf_bytes) and not any(
            i.severity == "error" and i.code.startswith("render") for i in issues
        )
        if pdf_bytes and images and ArtifactQAStatus.RENDER_FAILED.value not in statuses:
            ok = True

        kept = None
        if retain:
            kept = str(tmp_root)
        return RenderPipelineResult(
            ok=ok and bool(pdf_bytes),
            office_bytes=office_bytes,
            pdf_bytes=pdf_bytes,
            page_images=images,
            issues=issues,
            statuses=statuses,
            libreoffice_used=lo_used,
            workspace_kept=kept,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            notes=notes,
        )
    finally:
        if not retain:
            shutil.rmtree(tmp_root, ignore_errors=True)
