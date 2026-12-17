"""Simple on-disk file store for Hub downloads / user uploads."""

from __future__ import annotations

import json
import os
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

FILES_ROOT = Path(os.getenv("HUB_FILES_DIR", "/data/hub-files"))


def _safe_name(name: str) -> str:
    name = (name or "file").strip().replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^\w.\-()+ ]+", "_", name)[:180]
    return name or "file"


def user_dir(hub_id: str, user_id: str) -> Path:
    path = FILES_ROOT / hub_id / user_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_bytes(
    *,
    hub_id: str,
    user_id: str,
    data: bytes,
    filename: str,
    content_type: str = "application/octet-stream",
    source: str = "upload",
    extra_meta: dict | None = None,
) -> dict:
    fid = str(uuid.uuid4())
    safe = _safe_name(filename)
    folder = user_dir(hub_id, user_id) / fid
    folder.mkdir(parents=True, exist_ok=True)
    blob = folder / "blob"
    meta_path = folder / "meta.json"
    blob.write_bytes(data)
    meta = {
        "id": fid,
        "filename": safe,
        "content_type": content_type,
        "size": len(data),
        "source": source,
        "created_at": datetime.now(UTC).isoformat(),
        "hub_id": hub_id,
        "user_id": user_id,
    }
    if extra_meta:
        meta.update(extra_meta)
    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return meta


def save_upload_for_llm(
    *,
    hub_id: str,
    user_id: str,
    data: bytes,
    filename: str,
    content_type: str = "application/octet-stream",
    source: str = "upload",
) -> dict:
    """Store original + Markdown twin for cheap model reading."""
    from ai_hub_agents.doc_convert import to_markdown

    original = save_bytes(
        hub_id=hub_id,
        user_id=user_id,
        data=data,
        filename=filename,
        content_type=content_type,
        source=source,
    )
    conv = to_markdown(data, filename=filename, content_type=content_type)
    result = {
        "original": original,
        "md": None,
        "markdown_preview": "",
        "convert": conv,
    }
    if not conv.get("ok"):
        # already markdown/text — mark original as llm-ready
        low = filename.lower()
        if low.endswith((".md", ".txt", ".markdown", ".csv", ".json", ".yaml", ".yml")) or (
            content_type.startswith("text/") or "json" in content_type
        ):
            original["llm_ready"] = True
            _rewrite_meta(hub_id, user_id, original["id"], original)
            result["markdown_preview"] = data.decode("utf-8", errors="replace")[:12000]
        return result

    stem = Path(_safe_name(filename)).stem or "document"
    md_name = f"{stem}.llm.md"
    header = (
        f"<!-- converted from {original['filename']} ({conv.get('format')}) "
        f"for cheap LLM reading -->\n\n"
    )
    md_bytes = (header + conv["markdown"]).encode("utf-8")
    md_meta = save_bytes(
        hub_id=hub_id,
        user_id=user_id,
        data=md_bytes,
        filename=md_name,
        content_type="text/markdown",
        source="llm_convert",
        extra_meta={
            "llm_ready": True,
            "source_file_id": original["id"],
            "source_format": conv.get("format"),
        },
    )
    original["md_file_id"] = md_meta["id"]
    original["llm_ready"] = False
    _rewrite_meta(hub_id, user_id, original["id"], original)
    result["md"] = md_meta
    result["markdown_preview"] = conv["markdown"][:12000]
    return result


def _rewrite_meta(hub_id: str, user_id: str, file_id: str, meta: dict) -> None:
    path = user_dir(hub_id, user_id) / file_id / "meta.json"
    path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


def load_meta(hub_id: str, user_id: str, file_id: str) -> dict | None:
    meta_path = user_dir(hub_id, user_id) / file_id / "meta.json"
    if not meta_path.exists():
        return None
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def load_bytes(hub_id: str, user_id: str, file_id: str) -> tuple[dict, bytes] | None:
    folder = user_dir(hub_id, user_id) / file_id
    meta_path = folder / "meta.json"
    blob = folder / "blob"
    if not meta_path.exists() or not blob.exists():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    return meta, blob.read_bytes()


def describe_for_prompt(meta: dict) -> str:
    bits = [
        f"file_id={meta.get('id')}",
        f"name={meta.get('filename')}",
        f"type={meta.get('content_type')}",
        f"size={meta.get('size')}",
        f"source={meta.get('source')}",
    ]
    if meta.get("md_file_id"):
        bits.append(f"md_file_id={meta['md_file_id']} (prefer this for reading)")
    if meta.get("llm_ready"):
        bits.append("llm_ready=true")
    return " ".join(bits)


def read_for_llm(
    hub_id: str,
    user_id: str,
    file_id: str,
    *,
    max_chars: int = 20000,
) -> dict:
    """Prefer Markdown twin; otherwise convert on the fly."""
    from ai_hub_agents.doc_convert import to_markdown

    packed = load_bytes(hub_id, user_id, file_id)
    if not packed:
        return {"ok": False, "error": "file not found"}
    meta, data = packed
    md_id = meta.get("md_file_id")
    if md_id:
        md_packed = load_bytes(hub_id, user_id, md_id)
        if md_packed:
            md_meta, md_data = md_packed
            text = md_data.decode("utf-8", errors="replace")
            return {
                "ok": True,
                "file_id": file_id,
                "md_file_id": md_id,
                "filename": md_meta.get("filename"),
                "content_type": "text/markdown",
                "text": text[:max_chars] + ("…[truncated]" if len(text) > max_chars else ""),
                "llm_ready": True,
            }
    if meta.get("llm_ready") or (meta.get("content_type") or "").startswith("text/"):
        text = data.decode("utf-8", errors="replace")
        return {
            "ok": True,
            "file_id": file_id,
            "filename": meta.get("filename"),
            "content_type": meta.get("content_type"),
            "text": text[:max_chars] + ("…[truncated]" if len(text) > max_chars else ""),
            "llm_ready": True,
        }
    conv = to_markdown(data, filename=meta.get("filename") or "", content_type=meta.get("content_type") or "")
    if conv.get("ok"):
        text = conv["markdown"]
        return {
            "ok": True,
            "file_id": file_id,
            "filename": meta.get("filename"),
            "content_type": "text/markdown",
            "text": text[:max_chars] + ("…[truncated]" if len(text) > max_chars else ""),
            "converted_from": conv.get("format"),
            "llm_ready": True,
            "note": conv.get("note") or "converted on the fly",
        }
    return {
        "ok": False,
        "file_id": file_id,
        "error": conv.get("note") or "cannot convert to text",
        "filename": meta.get("filename"),
    }


HUB_FILE_READ_SPEC = {
    "type": "function",
    "function": {
        "name": "hub_file_read",
        "description": (
            "Read a Hub file as text/Markdown for the model. "
            "Office uploads (docx/pptx/xlsx/pdf) are auto-converted to Markdown twins — cheap to read. "
            "Pass original file_id or md_file_id."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string"},
                "as_text": {"type": "boolean"},
                "max_chars": {"type": "integer"},
            },
            "required": ["file_id"],
        },
    },
}
