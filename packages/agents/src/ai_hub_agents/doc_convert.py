"""Convert office/binary docs → Markdown (cheap for LLMs). No heavy deps required.

Supports: txt/md/csv/json/html, docx, pptx, xlsx, odt, pdf (if pypdf installed).
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

W_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
A_NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
P_NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main"}
S_NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


class _HTMLText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):  # noqa: ANN001
        if tag in {"script", "style"}:
            self._skip += 1
        if tag in {"p", "div", "br", "h1", "h2", "h3", "li", "tr"}:
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("- ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.parts.append(data.strip())


def _looks_text(data: bytes) -> bool:
    sample = data[:2000]
    if not sample:
        return True
    if b"\x00" in sample:
        return False
    try:
        sample.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def _docx_to_md(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("word/document.xml")
    root = ET.fromstring(xml)
    lines: list[str] = []
    for p in root.findall(".//w:p", W_NS):
        texts = [t.text or "" for t in p.findall(".//w:t", W_NS)]
        line = "".join(texts).strip()
        if not line:
            continue
        style = p.find(".//w:pStyle", W_NS)
        val = style.get(f"{{{W_NS['w']}}}val") if style is not None else ""
        if val and "Heading1" in val:
            lines.append(f"# {line}")
        elif val and "Heading2" in val:
            lines.append(f"## {line}")
        elif val and "Heading3" in val:
            lines.append(f"### {line}")
        else:
            lines.append(line)
    return "\n\n".join(lines).strip()


def _pptx_to_md(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = sorted(
            n for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")
        )
        parts: list[str] = []
        for i, name in enumerate(names, start=1):
            root = ET.fromstring(z.read(name))
            texts = [t.text.strip() for t in root.findall(".//a:t", A_NS) if t.text and t.text.strip()]
            # de-dupe consecutive
            cleaned: list[str] = []
            for t in texts:
                if not cleaned or cleaned[-1] != t:
                    cleaned.append(t)
            if not cleaned:
                continue
            title, *rest = cleaned
            parts.append(f"## Slide {i}: {title}")
            for bullet in rest:
                parts.append(f"- {bullet}")
            parts.append("")
    return "\n".join(parts).strip()


def _xlsx_to_md(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("main:si", S_NS):
                texts = [t.text or "" for t in si.findall(".//main:t", S_NS)]
                shared.append("".join(texts))
        sheet_names = sorted(
            n for n in z.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
        )
        out: list[str] = []
        for sname in sheet_names[:5]:
            root = ET.fromstring(z.read(sname))
            rows_out: list[list[str]] = []
            for row in root.findall("main:sheetData/main:row", S_NS)[:200]:
                cells: list[str] = []
                for c in row.findall("main:c", S_NS):
                    v = c.find("main:v", S_NS)
                    raw = v.text if v is not None else ""
                    if c.get("t") == "s" and raw.isdigit():
                        idx = int(raw)
                        cells.append(shared[idx] if idx < len(shared) else raw)
                    else:
                        cells.append(raw or "")
                if any(cells):
                    rows_out.append(cells)
            if not rows_out:
                continue
            out.append(f"## {sname.split('/')[-1]}")
            width = max(len(r) for r in rows_out)
            header = rows_out[0] + [""] * (width - len(rows_out[0]))
            out.append("| " + " | ".join(header) + " |")
            out.append("| " + " | ".join("---" for _ in header) + " |")
            for r in rows_out[1:80]:
                rr = r + [""] * (width - len(r))
                out.append("| " + " | ".join(rr) + " |")
            out.append("")
    return "\n".join(out).strip()


def _odt_to_md(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("content.xml")
    # strip tags coarsely
    text = re.sub(rb"<text:h[^>]*>", b"\n## ", xml)
    text = re.sub(rb"<text:p[^>]*>", b"\n", text)
    text = re.sub(rb"<[^>]+>", b" ", text)
    return re.sub(r"[ \t]+", " ", text.decode("utf-8", errors="replace")).strip()


def _pdf_to_md(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    reader = PdfReader(io.BytesIO(data))
    pages: list[str] = []
    for i, page in enumerate(reader.pages[:40], start=1):
        t = (page.extract_text() or "").strip()
        if t:
            pages.append(f"## Page {i}\n\n{t}")
    return "\n\n".join(pages).strip()


def _html_to_md(data: bytes) -> str:
    parser = _HTMLText()
    parser.feed(data.decode("utf-8", errors="replace"))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(parser.parts)).strip()


def _csv_to_md(data: bytes) -> str:
    text = data.decode("utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    def pad(r: list[str]) -> list[str]:
        return r + [""] * (width - len(r))
    lines = [
        "| " + " | ".join(pad(rows[0])) + " |",
        "| " + " | ".join("---" for _ in range(width)) + " |",
    ]
    for r in rows[1:200]:
        lines.append("| " + " | ".join(pad(r)) + " |")
    return "\n".join(lines)


def to_markdown(
    data: bytes,
    *,
    filename: str = "",
    content_type: str = "",
    max_chars: int = 80_000,
) -> dict:
    """Return {ok, markdown, format, note}."""
    name = (filename or "").lower()
    ctype = (content_type or "").lower()
    fmt = "unknown"
    md = ""
    note = ""

    try:
        if name.endswith(".docx") or "wordprocessingml" in ctype:
            fmt, md = "docx", _docx_to_md(data)
        elif name.endswith(".pptx") or "presentationml" in ctype:
            fmt, md = "pptx", _pptx_to_md(data)
        elif name.endswith((".xlsx", ".xlsm")) or "spreadsheetml" in ctype:
            fmt, md = "xlsx", _xlsx_to_md(data)
        elif name.endswith(".odt") or "opendocument.text" in ctype:
            fmt, md = "odt", _odt_to_md(data)
        elif name.endswith(".pdf") or "pdf" in ctype:
            fmt, md = "pdf", _pdf_to_md(data)
            if not md:
                note = "PDF text extract failed or pypdf missing — install pypdf for better OCR-less extract"
        elif name.endswith((".html", ".htm")) or "text/html" in ctype:
            fmt, md = "html", _html_to_md(data)
        elif name.endswith(".csv") or "text/csv" in ctype:
            fmt, md = "csv", _csv_to_md(data)
        elif name.endswith((".md", ".markdown", ".txt", ".json", ".yaml", ".yml", ".py", ".ts", ".js")) or (
            ctype.startswith("text/") or "json" in ctype
        ):
            fmt = name.rsplit(".", 1)[-1] if "." in name else "text"
            md = data.decode("utf-8", errors="replace")
        elif _looks_text(data):
            fmt, md = "text", data.decode("utf-8", errors="replace")
        else:
            return {
                "ok": False,
                "format": fmt,
                "markdown": "",
                "note": "binary format not supported for markdown convert",
            }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "format": fmt, "markdown": "", "note": f"convert error: {exc}"}

    md = (md or "").strip()
    truncated = len(md) > max_chars
    if truncated:
        md = md[:max_chars] + "\n\n…[truncated for LLM]"
    return {
        "ok": bool(md),
        "format": fmt,
        "markdown": md,
        "chars": len(md),
        "truncated": truncated,
        "note": note,
    }
