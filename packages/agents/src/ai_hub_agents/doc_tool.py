"""Create/edit Hub documents — delegates Office render to Artifact Factory (typed + QA)."""

from __future__ import annotations

import csv
import io
import json
import os
import re
from typing import Any
from xml.sax.saxutils import escape

from ai_hub_agents.doc_ooxml_legacy import _docx_bytes, _gost_docx_bytes, _pptx_bytes
from ai_hub_agents.files_store import load_bytes, save_bytes

DOC_CREATE_SPEC = {
    "type": "function",
    "function": {
        "name": "doc_create",
        "description": (
            "Create a downloadable document via Artifact Factory (typed content → render → QA). "
            "Formats: md, txt, csv, html, pptx, docx, gost_docx, json. "
            "PPTX slides MUST use a known layout: title|section|bullets|steps|two_col|quote|"
            "image|closing|chart|timeline. Unknown fields rejected. "
            "theme: {template_id, primary, accent, background, text, footer, brand, logo_file_id}. "
            "Templates: neutral_pro|slate_dark|paper_light|teal_ops. "
            "DOCX profiles via meta.profile or format=gost_docx (gost_oriented layout — NOT "
            "certified ГОСТ-compliant). Prefer brand_extract/media_fetch before decks. "
            "Response includes qa report; fix repair_hints and re-create if failed."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "format": {
                    "type": "string",
                    "description": "md|txt|csv|html|pptx|docx|gost_docx|json",
                },
                "filename": {"type": "string"},
                "title": {"type": "string"},
                "content": {
                    "type": "string",
                    "description": "Full text for md/txt/html (markdown or plain)",
                },
                "slides": {
                    "type": "array",
                    "description": "Typed pptx slides (layout discriminator required)",
                    "items": {"type": "object"},
                },
                "theme": {
                    "type": "object",
                    "description": "template_id + colors + logo_file_id — not a fixed company pack",
                },
                "meta": {
                    "type": "object",
                    "description": "org, city, year, subtitle, profile=business_report|…",
                },
                "rows": {
                    "type": "array",
                    "description": "For csv: array of row arrays, first row = header",
                    "items": {"type": "array", "items": {"type": "string"}},
                },
                "sections": {
                    "type": "array",
                    "description": "For docx/gost_docx: [{heading, paragraphs: string[]}]",
                    "items": {"type": "object"},
                },
            },
            "required": ["format"],
        },
    },
}

HUB_FILE_WRITE_SPEC = {
    "type": "function",
    "function": {
        "name": "hub_file_write",
        "description": (
            "Overwrite or create a text Hub file (md/txt/csv/html/json) by file_id or new filename. "
            "Use for iterative edits: read with hub_file_read, then write updated content."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string", "description": "Existing file to overwrite"},
                "filename": {"type": "string"},
                "content": {"type": "string"},
                "content_type": {"type": "string"},
            },
            "required": ["content"],
        },
    },
}


def _safe_filename(name: str, ext: str) -> str:
    name = (name or "document").strip()
    name = re.sub(r"[^\w.\-()+ ]+", "_", name)[:120] or "document"
    if not name.lower().endswith(f".{ext}"):
        name = f"{name}.{ext}"
    return name



def _load_image_for_factory(hub_id: str, user_id: str, file_id: str | None, url: str | None) -> bytes | None:
    if file_id:
        try:
            packed = load_bytes(hub_id, user_id, file_id)
            if packed:
                _meta, blob = packed
                return blob
        except Exception:  # noqa: BLE001
            return None
    _ = url  # URL fetch stays in media_tool; factory receives file_ids
    return None


def doc_create(
    *,
    hub_id: str,
    user_id: str,
    format: str,
    filename: str | None = None,
    title: str | None = None,
    content: str | None = None,
    slides: list | None = None,
    theme: dict | None = None,
    meta: dict | None = None,
    rows: list | None = None,
    sections: list | None = None,
) -> dict:
    fmt = (format or "md").lower().strip().lstrip(".")
    title = title or "Document"
    word_ctype = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ctype_map = {
        "md": "text/markdown",
        "txt": "text/plain",
        "csv": "text/csv",
        "html": "text/html",
        "json": "application/json",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "docx": word_ctype,
        "gost_docx": word_ctype,
    }
    if fmt not in ctype_map:
        return {"ok": False, "error": f"unsupported format: {fmt}"}

    use_legacy = os.getenv("AIHUB_ARTIFACT_LEGACY", "").lower() in {"1", "true", "yes"}
    pptx_info: dict[str, Any] = {}
    qa_payload: dict[str, Any] | None = None
    companions: list[dict] = []
    data: bytes | None = None

    # Artifact Factory path for Office + text (csv/json stay local)
    if not use_legacy and fmt in {"pptx", "docx", "gost_docx", "md", "html", "txt"}:
        from ai_hub_artifact_factory.delivery import deliver
        from ai_hub_artifact_factory.factory import ArtifactFactory

        factory = ArtifactFactory(
            load_image=lambda fid, url: _load_image_for_factory(hub_id, user_id, fid, url)
        )
        profile = None
        if isinstance(meta, dict):
            profile = meta.get("profile")
        built = factory.create(
            format=fmt,
            title=title,
            content=content,
            slides=list(slides or []) if slides is not None else None,
            theme=theme if isinstance(theme, dict) else None,
            meta=meta if isinstance(meta, dict) else None,
            sections=list(sections or []) if sections is not None else None,
            profile=str(profile) if profile else None,
        )
        if built.get("delegate_legacy"):
            use_legacy = True
        elif not built.get("ok"):
            return {
                "ok": False,
                "error": built.get("error") or "artifact_factory_failed",
                "details": built.get("details"),
                "repair_hints": built.get("repair_hints") or [],
            }
        else:
            save_fmt = "docx" if fmt == "gost_docx" else built.get("ext") or fmt
            fname = _safe_filename(filename or title, save_fmt)
            delivered = deliver(
                hub_id=hub_id,
                user_id=user_id,
                primary_bytes=built["bytes"],
                filename=fname,
                content_type=built["content_type"],
                qa=built.get("qa") or {},
                markdown=built.get("markdown"),
                pdf_bytes=built.get("pdf_bytes"),
                save_bytes=save_bytes,
            )
            qa_payload = built.get("qa")
            companions = delivered.get("companions") or []
            text = (
                f"Created {delivered['filename']} ({delivered['size']} bytes), "
                f"file_id={delivered['file_id']}"
            )
            if qa_payload:
                text += (
                    f" QA passed={qa_payload.get('passed')} score={qa_payload.get('score')}. "
                    "Call counts are not quality proof — see qa companions."
                )
                if not qa_payload.get("passed"):
                    hints = "; ".join(built.get("repair_hints") or [])[:500]
                    text += f" QA FAILED — repair: {hints}"
            if fmt == "gost_docx":
                text += " Note: gost_oriented profile is NOT certified ГОСТ-compliant."
            return {
                "ok": True,
                "file_id": delivered["file_id"],
                "filename": delivered["filename"],
                "content_type": delivered["content_type"],
                "size": delivered["size"],
                "qa": qa_payload,
                "companions": companions,
                "repair_hints": built.get("repair_hints") or [],
                "gost_compliance_claimed": False,
                "text": text,
            }

    if fmt == "pptx":
        data = _pptx_bytes(
            title,
            list(slides or []),
            theme=theme if isinstance(theme, dict) else None,
            hub_id=hub_id,
            user_id=user_id,
            info=pptx_info,
        )
    elif fmt == "gost_docx":
        data = _gost_docx_bytes(
            title,
            list(sections or []),
            meta=meta if isinstance(meta, dict) else None,
            content=content,
        )
        fmt = "docx"  # saved as .docx
    elif fmt == "docx":
        data = _docx_bytes(title, list(sections or []), content=content)
    elif fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        for row in rows or [["col1", "col2"], ["a", "b"]]:
            w.writerow([str(x) for x in row])
        data = buf.getvalue().encode("utf-8-sig")
    elif fmt == "json":
        payload: Any = json.loads(content) if content and content.strip().startswith(("{", "[")) else {
            "title": title,
            "content": content,
            "slides": slides,
            "sections": sections,
        }
        data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    elif fmt == "html":
        body = content or ""
        if "<html" not in body.lower():
            body = (
                f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{escape(title)}</title></head>"
                f"<body><h1>{escape(title)}</h1><pre style='white-space:pre-wrap;font-family:sans-serif'>"
                f"{escape(body)}</pre></body></html>"
            )
        data = body.encode("utf-8")
    else:
        # md / txt
        text_body = content if content is not None else f"# {title}\n"
        if fmt == "md" and title and not text_body.lstrip().startswith("#"):
            text_body = f"# {title}\n\n{text_body}"
        data = text_body.encode("utf-8")

    assert data is not None
    fname = _safe_filename(filename or title, fmt)
    meta_saved = save_bytes(
        hub_id=hub_id,
        user_id=user_id,
        data=data,
        filename=fname,
        content_type=ctype_map[fmt if fmt != "gost_docx" else "docx"],
        source="doc_create_legacy" if use_legacy else "doc_create",
    )
    text = f"Created {meta_saved['filename']} ({meta_saved['size']} bytes), file_id={meta_saved['id']}"
    warn = ""
    if fmt == "pptx" and pptx_info.get("logo_rejected_tiny"):
        warn = (
            " WARNING: logo was REJECTED (favicon/too small <64px). "
            "Call brand_extract again and pick a larger logos[].file_id, or media_fetch a real wordmark URL, "
            "then doc_create again — do not ship this draft as final."
        )
        text += warn
    return {
        "ok": True,
        "file_id": meta_saved["id"],
        "filename": meta_saved["filename"],
        "content_type": meta_saved["content_type"],
        "size": meta_saved["size"],
        "format": fmt,
        "attach_to_reply": True,
        "pptx": pptx_info or None,
        "quality_warning": warn.strip() or None,
        "text": text,
    }


def hub_file_write(
    *,
    hub_id: str,
    user_id: str,
    content: str,
    file_id: str | None = None,
    filename: str | None = None,
    content_type: str | None = None,
) -> dict:
    data = (content or "").encode("utf-8")
    if file_id:
        packed = load_bytes(hub_id, user_id, file_id)
        if not packed:
            return {"ok": False, "error": f"file_id not found: {file_id}"}
        old_meta, _ = packed
        # overwrite blob in place
        import json

        from ai_hub_agents.files_store import user_dir

        folder = user_dir(hub_id, user_id) / file_id
        (folder / "blob").write_bytes(data)
        old_meta["size"] = len(data)
        if filename:
            old_meta["filename"] = filename
        if content_type:
            old_meta["content_type"] = content_type
        (folder / "meta.json").write_text(json.dumps(old_meta, ensure_ascii=False), encoding="utf-8")
        return {
            "ok": True,
            "file_id": file_id,
            "filename": old_meta["filename"],
            "size": len(data),
            "attach_to_reply": True,
            "content_type": old_meta.get("content_type"),
            "text": f"Updated {old_meta['filename']} ({len(data)} bytes)",
        }

    meta = save_bytes(
        hub_id=hub_id,
        user_id=user_id,
        data=data,
        filename=filename or "note.md",
        content_type=content_type or "text/plain",
        source="hub_file_write",
    )
    return {
        "ok": True,
        "file_id": meta["id"],
        "filename": meta["filename"],
        "size": meta["size"],
        "attach_to_reply": True,
        "content_type": meta["content_type"],
        "text": f"Wrote {meta['filename']} file_id={meta['id']}",
    }
