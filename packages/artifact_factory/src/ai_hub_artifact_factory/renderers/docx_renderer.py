"""DOCX renderer via python-docx — styles, headers/footers, tables, TOC flag."""

from __future__ import annotations

import io
from typing import Callable

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from ai_hub_artifact_factory.content_models import DocProfile, WordDocument

LoadImage = Callable[[str | None, str | None], bytes | None]


def render_docx(doc: WordDocument, *, load_image: LoadImage | None = None) -> bytes:
    document = Document()
    _setup_styles(document, doc.profile)
    _setup_header_footer(document, doc)

    if doc.profile == DocProfile.GOST_ORIENTED:
        _gost_title_page(document, doc)

    if doc.include_toc:
        p = document.add_paragraph("Содержание / Contents")
        p.style = "Heading 1"
        document.add_paragraph(
            "(TOC field: open in Word and update fields — structural placeholder, not auto-TOC claim.)"
        )
        document.add_page_break()

    if doc.content:
        for line in doc.content.splitlines():
            if line.strip().startswith("#"):
                level = min(3, len(line) - len(line.lstrip("#")))
                text = line.lstrip("#").strip()
                document.add_heading(text, level=level)
            elif line.strip():
                document.add_paragraph(line.strip())

    for sec in doc.sections:
        document.add_heading(sec.heading, level=1)
        for para in sec.paragraphs:
            document.add_paragraph(para)
        for block in sec.blocks:
            if block.kind == "page_break":
                document.add_page_break()
            elif block.kind == "heading":
                document.add_heading(block.text or "", level=block.level)
            elif block.kind == "bullets":
                for item in block.items:
                    document.add_paragraph(item, style="List Bullet")
            elif block.kind == "table" and block.rows:
                table = document.add_table(rows=len(block.rows), cols=len(block.rows[0]))
                table.style = "Table Grid"
                for ri, row in enumerate(block.rows):
                    for ci, cell in enumerate(row):
                        if ci < len(table.rows[ri].cells):
                            table.rows[ri].cells[ci].text = str(cell)
            elif block.kind == "image" and block.image and load_image:
                data = load_image(block.image.file_id, block.image.url)
                if data:
                    document.add_picture(io.BytesIO(data), width=Cm(12))
                    if block.caption:
                        cap = document.add_paragraph(block.caption)
                        cap.runs[0].italic = True if cap.runs else None
            elif block.kind == "quote" and block.text:
                q = document.add_paragraph(block.text)
                q.paragraph_format.left_indent = Cm(1)
            elif block.text:
                document.add_paragraph(block.text)

    if doc.citations:
        document.add_heading("Sources", level=1)
        for c in doc.citations:
            line = c.text
            if c.url:
                line += f" — {c.url}"
            if c.accessed_at:
                line += f" (accessed {c.accessed_at})"
            document.add_paragraph(line, style="List Number")

    # Explicit: never claim GOST compliance in metadata
    core = document.core_properties
    core.title = doc.title
    core.subject = doc.profile.value
    if doc.subtitle:
        core.comments = doc.subtitle[:200]

    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def _setup_styles(document: Document, profile: DocProfile) -> None:
    styles = document.styles
    normal = styles["Normal"]
    normal.font.name = "Times New Roman" if profile == DocProfile.GOST_ORIENTED else "Calibri"
    normal.font.size = Pt(14 if profile == DocProfile.GOST_ORIENTED else 11)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), normal.font.name)


def _setup_header_footer(document: Document, doc: WordDocument) -> None:
    section = document.sections[0]
    section.top_margin = Cm(2)
    section.bottom_margin = Cm(2)
    section.left_margin = Cm(3 if doc.profile == DocProfile.GOST_ORIENTED else 2.5)
    section.right_margin = Cm(1.5 if doc.profile == DocProfile.GOST_ORIENTED else 2)
    header = section.header
    header.paragraphs[0].text = doc.meta.get("org") or doc.title
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    from docx.oxml import OxmlElement

    def _add_page_number(paragraph) -> None:
        r = paragraph.add_run()
        fldChar1 = OxmlElement("w:fldChar")
        fldChar1.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = " PAGE "
        fldChar2 = OxmlElement("w:fldChar")
        fldChar2.set(qn("w:fldCharType"), "end")
        r._r.append(fldChar1)
        r._r.append(instr)
        r._r.append(fldChar2)

    p.text = ""
    _add_page_number(p)
    _ = RGBColor


def _gost_title_page(document: Document, doc: WordDocument) -> None:
    for _ in range(3):
        document.add_paragraph("")
    org = doc.meta.get("org") or ""
    if org:
        p = document.add_paragraph(org)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t = document.add_paragraph(doc.title)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in t.runs:
        run.bold = True
        run.font.size = Pt(16)
    if doc.subtitle:
        s = document.add_paragraph(doc.subtitle)
        s.alignment = WD_ALIGN_PARAGRAPH.CENTER
    note = document.add_paragraph("Пояснительная записка / инструкция")
    note.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for _ in range(4):
        document.add_paragraph("")
    city = doc.meta.get("city") or ""
    year = doc.meta.get("year") or ""
    foot = " ".join(x for x in (city, year) if x)
    if foot:
        f = document.add_paragraph(foot)
        f.alignment = WD_ALIGN_PARAGRAPH.CENTER
    document.add_page_break()
