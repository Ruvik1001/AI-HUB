"""Open/save round-trip textual integrity checks for OOXML."""

from __future__ import annotations

import io
import zipfile
from xml.etree import ElementTree as ET

from ai_hub_artifact_factory.qa.schema import VisualQAIssue

NS_W = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def roundtrip_text_check(
    data: bytes,
    *,
    kind: str,
    expected_snippets: list[str],
) -> list[VisualQAIssue]:
    """Verify key strings survive in packaged XML (compatibility / corruption check)."""
    issues: list[VisualQAIssue] = []
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if kind == "pptx":
                blob = b""
                for n in z.namelist():
                    if n.startswith("ppt/slides/slide") and n.endswith(".xml"):
                        blob += z.read(n)
                text = blob.decode("utf-8", errors="ignore")
            else:
                xml = z.read("word/document.xml")
                root = ET.fromstring(xml)
                texts = [t.text or "" for t in root.findall(".//w:t", NS_W)]
                text = " ".join(texts)
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as exc:
        return [
            VisualQAIssue(
                "roundtrip_unreadable",
                "error",
                f"Round-trip open failed: {exc}",
                issue_type="format",
                suggested_fix="Re-render; check OOXML integrity",
                confidence=1.0,
            )
        ]

    missing = [s for s in expected_snippets if s and s not in text]
    if missing:
        issues.append(
            VisualQAIssue(
                "roundtrip_text_missing",
                "error",
                f"Expected text missing after package write: {missing[:3]}",
                issue_type="format",
                evidence={"missing": missing[:8]},
                suggested_fix="Check encoding / renderer text runs",
                confidence=0.95,
            )
        )
    return issues
