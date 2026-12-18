"""Persist artifacts + QA reports + optional PDF/markdown companions."""

from __future__ import annotations

import json
from typing import Any, Callable

SaveBytes = Callable[..., dict]


def deliver(
    *,
    hub_id: str,
    user_id: str,
    primary_bytes: bytes,
    filename: str,
    content_type: str,
    qa: dict[str, Any],
    markdown: str | None = None,
    pdf_bytes: bytes | None = None,
    media_attribution: list[dict] | None = None,
    provenance: dict[str, Any] | None = None,
    save_bytes: SaveBytes,
) -> dict[str, Any]:
    primary = save_bytes(
        hub_id=hub_id,
        user_id=user_id,
        data=primary_bytes,
        filename=filename,
        content_type=content_type,
        source="artifact_factory",
        extra_meta={
            "qa": qa,
            "media_attribution": media_attribution or [],
            "provenance": provenance or {},
            "visual_qa_ready": bool(qa.get("visual_qa_ready")),
            "visual_check_not_performed": bool(qa.get("visual_check_not_performed")),
        },
    )
    extras: list[dict] = []
    if markdown:
        md_name = filename.rsplit(".", 1)[0] + ".md"
        extras.append(
            save_bytes(
                hub_id=hub_id,
                user_id=user_id,
                data=markdown.encode("utf-8"),
                filename=md_name,
                content_type="text/markdown",
                source="artifact_factory_md",
            )
        )
    if pdf_bytes:
        pdf_name = filename.rsplit(".", 1)[0] + ".preview.pdf"
        extras.append(
            save_bytes(
                hub_id=hub_id,
                user_id=user_id,
                data=pdf_bytes,
                filename=pdf_name,
                content_type="application/pdf",
                source="artifact_factory_pdf",
            )
        )
    qa_name = filename.rsplit(".", 1)[0] + ".qa.json"
    extras.append(
        save_bytes(
            hub_id=hub_id,
            user_id=user_id,
            data=json.dumps(qa, ensure_ascii=False, indent=2).encode("utf-8"),
            filename=qa_name,
            content_type="application/json",
            source="artifact_factory_qa",
        )
    )
    if provenance:
        prov_name = filename.rsplit(".", 1)[0] + ".provenance.json"
        extras.append(
            save_bytes(
                hub_id=hub_id,
                user_id=user_id,
                data=json.dumps(provenance, ensure_ascii=False, indent=2).encode("utf-8"),
                filename=prov_name,
                content_type="application/json",
                source="artifact_factory_provenance",
            )
        )
    return {
        "ok": True,
        "file_id": primary["id"],
        "filename": primary["filename"],
        "content_type": primary["content_type"],
        "size": primary["size"],
        "qa": qa,
        "provenance": provenance or {},
        "companions": [
            {"file_id": e["id"], "filename": e["filename"], "content_type": e["content_type"]}
            for e in extras
        ],
    }
