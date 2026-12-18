"""Markdown / HTML adapters — lightweight, no Office deps."""

from __future__ import annotations

from xml.sax.saxutils import escape

from ai_hub_artifact_factory.content_models import DeckDocument, WordDocument


def render_markdown_from_word(doc: WordDocument) -> str:
    parts = [f"# {doc.title}\n"]
    if doc.subtitle:
        parts.append(f"*{doc.subtitle}*\n")
    if doc.content:
        parts.append(doc.content.strip() + "\n")
    for sec in doc.sections:
        parts.append(f"\n## {sec.heading}\n")
        for p in sec.paragraphs:
            parts.append(p + "\n")
    if doc.citations:
        parts.append("\n## Sources\n")
        for c in doc.citations:
            line = f"- {c.text}"
            if c.url:
                line += f" ({c.url})"
            parts.append(line + "\n")
    return "".join(parts)


def render_markdown_from_deck(doc: DeckDocument) -> str:
    parts = [f"# {doc.title}\n"]
    if doc.narrative:
        parts.append(f"\n_{doc.narrative}_\n")
    for i, s in enumerate(doc.slides, 1):
        parts.append(f"\n## Slide {i}: {s.title}\n")
        if getattr(s, "speaker_notes", None):
            parts.append(f"Notes: {s.speaker_notes}\n")
        for b in getattr(s, "bullets", None) or []:
            parts.append(f"- {b}\n")
    return "".join(parts)


def render_html(title: str, body_md_or_text: str) -> bytes:
    body = escape(body_md_or_text)
    html = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<title>{escape(title)}</title></head><body>"
        f"<h1>{escape(title)}</h1>"
        f"<pre style='white-space:pre-wrap;font-family:system-ui,sans-serif'>{body}</pre>"
        "</body></html>"
    )
    return html.encode("utf-8")
