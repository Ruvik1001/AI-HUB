"""LibreOffice headless conversion — resource-limited, timeout-bound."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def soffice_binary() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def convert_to_pdf(
    office_bytes: bytes,
    *,
    suffix: str = ".pptx",
    timeout_seconds: float | None = None,
) -> tuple[bytes | None, str | None]:
    """Returns (pdf_bytes, error_code). Never raises on LO missing."""
    bin_path = soffice_binary()
    if not bin_path:
        return None, "libreoffice_not_installed"
    timeout = float(timeout_seconds or os.getenv("AIHUB_ARTIFACT_LO_TIMEOUT") or 120)
    suf = suffix if suffix.startswith(".") else f".{suffix}"
    with tempfile.TemporaryDirectory(prefix="aihub-art-lo-") as tmp:
        src = Path(tmp) / f"artifact{suf}"
        src.write_bytes(office_bytes)
        try:
            subprocess.run(
                [
                    bin_path,
                    "--headless",
                    "--nologo",
                    "--nolockcheck",
                    "--norestore",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    tmp,
                    str(src),
                ],
                check=True,
                capture_output=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return None, "libreoffice_timeout"
        except subprocess.CalledProcessError as exc:
            return None, f"libreoffice_failed:{exc.returncode}"
        pdfs = list(Path(tmp).glob("*.pdf"))
        if not pdfs:
            return None, "libreoffice_no_pdf"
        data = pdfs[0].read_bytes()
        if not data.startswith(b"%PDF"):
            return None, "libreoffice_invalid_pdf"
        return data, None
