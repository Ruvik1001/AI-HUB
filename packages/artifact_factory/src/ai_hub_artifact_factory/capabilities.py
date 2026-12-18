"""Honest artifact / visual QA capability reporting."""

from __future__ import annotations

import os
import shutil
from typing import Any

from ai_hub_artifact_factory.render.libreoffice import soffice_binary


def artifact_capability_report() -> dict[str, Any]:
    lo = soffice_binary() is not None
    stub_allowed = os.getenv("AIHUB_ARTIFACT_ALLOW_STUB_PDF", "").lower() in {"1", "true", "yes"}
    profile = (os.getenv("AIHUB_EXECUTION_PROFILE") or "dev").lower()
    if profile in {"production", "prod"} and not stub_allowed:
        stub_default = False
    else:
        stub_default = stub_allowed or profile not in {"production", "prod"}

    visual_status = "ready" if lo else "not_ready"
    # Never claim visual_qa=ready without soffice on this host/image
    return {
        "status": "beta",
        "label": "Artifact Factory",
        "detail": (
            "DOCX/PPTX structural QA always; "
            + (
                "LibreOffice present — visual_qa may be ready after render"
                if lo
                else "visual_check_not_performed until LibreOffice/pinned container"
            )
        ),
        "visual_qa": visual_status,
        "visual_qa_ready_claim_allowed": False if not lo else True,
        "libreoffice_available": lo,
        "stub_pdf_allowed": stub_default,
        "render_image": os.getenv("AIHUB_IMAGE_ARTIFACT") or os.getenv("AIHUB_ARTIFACT_LO_IMAGE"),
        "formats": ["pptx", "docx", "gost_docx", "md", "html"],
    }


def soffice_on_path() -> bool:
    return bool(shutil.which("soffice") or shutil.which("libreoffice"))
