"""Input validation for office artifacts before render/conversion."""

from __future__ import annotations

from ai_hub_artifact_factory.qa.schema import VisualQAIssue

MAX_OFFICE_BYTES = 25 * 1024 * 1024  # 25 MiB
ALLOWED_SUFFIX = {".pptx", ".docx", ".pdf"}


def validate_office_bytes(data: bytes, *, suffix: str) -> list[VisualQAIssue]:
    issues: list[VisualQAIssue] = []
    suf = suffix if suffix.startswith(".") else f".{suffix}"
    if suf not in ALLOWED_SUFFIX:
        issues.append(
            VisualQAIssue(
                "unsupported_type",
                "error",
                f"Unsupported artifact type {suf}",
                issue_type="format",
                suggested_fix="Use pptx or docx",
                confidence=1.0,
            )
        )
    if not data:
        issues.append(
            VisualQAIssue(
                "empty_file",
                "error",
                "Empty artifact bytes",
                issue_type="format",
                suggested_fix="Re-render",
                confidence=1.0,
            )
        )
        return issues
    if len(data) > MAX_OFFICE_BYTES:
        issues.append(
            VisualQAIssue(
                "file_too_large",
                "error",
                f"Artifact {len(data)} bytes exceeds {MAX_OFFICE_BYTES}",
                issue_type="format",
                evidence={"size": len(data)},
                suggested_fix="Reduce embedded media",
                confidence=1.0,
            )
        )
    # ZIP / PDF magic
    if suf in {".pptx", ".docx"} and not data.startswith(b"PK"):
        issues.append(
            VisualQAIssue(
                "corrupt_or_malicious_header",
                "error",
                "OOXML must start with PK zip magic",
                issue_type="format",
                suggested_fix="Reject input; re-render from typed model",
                confidence=1.0,
            )
        )
    if suf == ".pdf" and not data.startswith(b"%PDF"):
        issues.append(
            VisualQAIssue(
                "corrupt_pdf_header",
                "error",
                "PDF magic missing",
                issue_type="format",
                suggested_fix="Re-run LibreOffice conversion",
                confidence=1.0,
            )
        )
    # Polyglot / ZIP bomb soft signals
    if data.startswith(b"PK") and len(data) < 64:
        issues.append(
            VisualQAIssue(
                "suspicious_tiny_zip",
                "error",
                "OOXML zip suspiciously small",
                issue_type="format",
                suggested_fix="Reject",
                confidence=0.95,
            )
        )
    return issues
