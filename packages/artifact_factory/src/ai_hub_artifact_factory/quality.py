"""Deterministic structural QA + optional LibreOffice preview. Not tool-call counts."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from ai_hub_artifact_factory.content_models import DeckDocument, WordDocument

NS_A = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
NS_P = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main"}
NS_W = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


@dataclass
class QAIssue:
    code: str
    severity: str  # error | warning
    message: str
    repair_hint: str = ""


@dataclass
class QAReport:
    passed: bool
    score: float
    issues: list[QAIssue] = field(default_factory=list)
    pdf_preview_path: str | None = None
    libreoffice_used: bool = False
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "score": round(self.score, 3),
            "issues": [
                {
                    "code": i.code,
                    "severity": i.severity,
                    "message": i.message,
                    "repair_hint": i.repair_hint,
                }
                for i in self.issues
            ],
            "pdf_preview_path": self.pdf_preview_path,
            "libreoffice_used": self.libreoffice_used,
            "notes": self.notes,
        }


PLACEHOLDER_MARKERS = (
    "lorem ipsum",
    "TODO",
    "TBD",
    "placeholder",
    "[image unavailable",
    "xxx",
)


def qa_deck_model(doc: DeckDocument) -> list[QAIssue]:
    issues: list[QAIssue] = []
    titles = [s.title.strip().lower() for s in doc.slides]
    if len(titles) != len(set(titles)) and len(titles) > 2:
        issues.append(
            QAIssue(
                "duplicate_titles",
                "warning",
                "Repeated slide titles",
                "Vary titles; one idea per slide",
            )
        )
    layouts = [getattr(s.layout, "value", str(s.layout)) for s in doc.slides]
    if len(layouts) >= 5 and len(set(layouts)) == 1:
        issues.append(
            QAIssue(
                "layout_monotony",
                "warning",
                "All slides use the same layout",
                "Alternate section/bullets/two_col/chart",
            )
        )
    for i, s in enumerate(doc.slides):
        bullets = getattr(s, "bullets", None) or []
        if len(bullets) > 7:
            issues.append(
                QAIssue(
                    "bullet_overload",
                    "warning",
                    f"Slide {i + 1} has {len(bullets)} bullets",
                    "Split or use diagram/timeline",
                )
            )
        blob = " ".join(
            [
                s.title,
                getattr(s, "body", None) or "",
                " ".join(bullets),
            ]
        ).lower()
        for ph in PLACEHOLDER_MARKERS:
            if ph.lower() in blob:
                issues.append(
                    QAIssue(
                        "placeholder_text",
                        "error",
                        f"Slide {i + 1} contains placeholder '{ph}'",
                        "Replace with real content or remove slide",
                    )
                )
                break
        if not s.title.strip():
            issues.append(
                QAIssue("empty_title", "error", f"Slide {i + 1} empty title", "Add a clear title")
            )
    if len(doc.slides) < 2:
        issues.append(QAIssue("too_short", "warning", "Deck has fewer than 2 slides", "Expand narrative"))
    return issues


def qa_word_model(doc: WordDocument) -> list[QAIssue]:
    issues: list[QAIssue] = []
    if doc.profile.value == "gost_oriented":
        issues.append(
            QAIssue(
                "gost_not_certified",
                "warning",
                "GOST-oriented profile applied — not certified ГОСТ-compliant",
                "Run golden GOST tests before claiming compliance",
            )
        )
    text_blob = (doc.content or "") + " ".join(
        p for s in doc.sections for p in ([s.heading] + s.paragraphs)
    )
    for ph in PLACEHOLDER_MARKERS:
        if ph.lower() in text_blob.lower():
            issues.append(
                QAIssue(
                    "placeholder_text",
                    "error",
                    f"Document contains placeholder '{ph}'",
                    "Replace placeholders",
                )
            )
            break
    if not doc.sections and len((doc.content or "").strip()) < 40:
        issues.append(QAIssue("too_thin", "error", "Document body too thin", "Add sections"))
    return issues


def qa_pptx_bytes(data: bytes) -> list[QAIssue]:
    issues: list[QAIssue] = []
    try:
        with zipfile.ZipFile(__import__("io").BytesIO(data)) as z:
            names = z.namelist()
            if "[Content_Types].xml" not in names:
                issues.append(QAIssue("corrupt_zip", "error", "Missing Content_Types", "Re-render"))
                return issues
            slides = [n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
            if not slides:
                issues.append(QAIssue("no_slides", "error", "No slides in package", "Re-render"))
            for sn in slides:
                xml = z.read(sn)
                if b"<a:t>" not in xml and b"<a:t " not in xml:
                    issues.append(
                        QAIssue(
                            "empty_slide",
                            "warning",
                            f"{sn} appears text-empty",
                            "Ensure title/body present",
                        )
                    )
                # very small slide XML often means broken
                if len(xml) < 200:
                    issues.append(QAIssue("tiny_slide_xml", "error", f"{sn} too small", "Re-render"))
            # font references — soft check
            if not any(n.startswith("ppt/slideLayouts") or n.startswith("ppt/slideMasters") for n in names):
                issues.append(
                    QAIssue(
                        "missing_masters",
                        "warning",
                        "No slide master/layout parts (blank layout path)",
                        "Acceptable for blank-layout renders",
                    )
                )
    except zipfile.BadZipFile:
        issues.append(QAIssue("bad_zip", "error", "Not a valid OOXML zip", "Re-render"))
    return issues


def qa_docx_bytes(data: bytes) -> list[QAIssue]:
    issues: list[QAIssue] = []
    try:
        with zipfile.ZipFile(__import__("io").BytesIO(data)) as z:
            names = z.namelist()
            if "word/document.xml" not in names:
                issues.append(QAIssue("no_document_xml", "error", "Missing word/document.xml", "Re-render"))
                return issues
            xml = z.read("word/document.xml")
            if b"<w:t" not in xml:
                issues.append(QAIssue("empty_doc", "error", "No text runs in document", "Add content"))
            root = ET.fromstring(xml)
            texts = [t.text or "" for t in root.findall(".//w:t", NS_W)]
            joined = " ".join(texts)
            if len(joined.strip()) < 20:
                issues.append(QAIssue("too_thin_xml", "error", "Extracted text too short", "Expand body"))
    except zipfile.BadZipFile:
        issues.append(QAIssue("bad_zip", "error", "Not a valid OOXML zip", "Re-render"))
    return issues


def score_issues(issues: list[QAIssue]) -> tuple[bool, float]:
    if any(i.severity == "error" for i in issues):
        return False, max(0.0, 0.5 - 0.1 * sum(1 for i in issues if i.severity == "error"))
    warn = sum(1 for i in issues if i.severity == "warning")
    score = max(0.6, 1.0 - 0.05 * warn)
    return True, score


def try_libreoffice_pdf(office_bytes: bytes, *, suffix: str = ".pptx") -> tuple[bytes | None, str | None]:
    """Optional PDF export. Returns (pdf_bytes, error_note)."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return None, "libreoffice_not_installed"
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"artifact{suffix}"
        src.write_bytes(office_bytes)
        try:
            subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(src)],
                check=True,
                capture_output=True,
                timeout=120,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            return None, f"libreoffice_failed:{exc}"
        pdf = Path(tmp) / "artifact.pdf"
        if not pdf.exists():
            # soffice may rename
            pdfs = list(Path(tmp).glob("*.pdf"))
            if not pdfs:
                return None, "libreoffice_no_pdf"
            pdf = pdfs[0]
        return pdf.read_bytes(), None


def run_qa(
    *,
    kind: str,
    model: DeckDocument | WordDocument | None,
    data: bytes,
    attempt_libreoffice: bool = False,
) -> QAReport:
    issues: list[QAIssue] = []
    notes: list[str] = []
    if kind == "pptx":
        if isinstance(model, DeckDocument):
            issues.extend(qa_deck_model(model))
        issues.extend(qa_pptx_bytes(data))
    elif kind in {"docx", "gost_docx"}:
        if isinstance(model, WordDocument):
            issues.extend(qa_word_model(model))
        issues.extend(qa_docx_bytes(data))
    else:
        notes.append(f"structural_qa_skipped_for:{kind}")

    pdf_path = None
    lo_used = False
    if attempt_libreoffice and kind in {"pptx", "docx", "gost_docx"}:
        pdf, err = try_libreoffice_pdf(data, suffix=f".{kind if kind != 'gost_docx' else 'docx'}")
        if pdf:
            lo_used = True
            notes.append("pdf_preview_generated")
            # keep in-memory only; caller may persist
            pdf_path = "memory:preview.pdf"
            # Store note size as openability proof
            notes.append(f"pdf_bytes={len(pdf)}")
        elif err:
            notes.append(err)

    passed, score = score_issues(issues)
    return QAReport(
        passed=passed,
        score=score,
        issues=issues,
        pdf_preview_path=pdf_path,
        libreoffice_used=lo_used,
        notes=notes,
    )
