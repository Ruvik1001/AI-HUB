"""Create/edit Hub documents: md, txt, csv, html, pptx, docx (no extra pip deps)."""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from typing import Any
from xml.sax.saxutils import escape

from ai_hub_agents.files_store import load_bytes, save_bytes

DOC_CREATE_SPEC = {
    "type": "function",
    "function": {
        "name": "doc_create",
        "description": (
            "Create a downloadable document for the user and save it in Hub files. "
            "Formats: md, txt, csv, html, pptx, docx, json. "
            "For pptx: first brand_extract(site_url) and/or media_fetch for logos/photos. "
            "theme: {primary,accent,background,text,muted,card,footer,brand, "
            "logo_file_id|logo_url|logo_b64}. "
            "Each slide may include image_file_id|image_url|image_b64 "
            "(user photo, stock, site asset) + image_placement=side|hero|background. "
            "layouts: title|section|bullets|steps|two_col|quote|image|closing. "
            "For GOST/Word reports: format=gost_docx with meta={org,title,city,year} "
            "and sections=[{heading, paragraphs: string[]}] — layout is scripted, not LLM XML. "
            "Never hardcode one brand — pull media from the URL/files the user gave."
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
                    "description": "pptx slides with layout + content + optional images",
                    "items": {"type": "object"},
                },
                "theme": {
                    "type": "object",
                    "description": (
                        "Colors + logo_file_id/logo_url/logo_b64/footer/brand from brand_extract "
                        "or user assets — not a fixed company pack"
                    ),
                },
                "meta": {
                    "type": "object",
                    "description": "For gost_docx: org, title, city, year, subtitle",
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


def _hex_rgb(value: str | None, fallback: str) -> str:
    raw = (value or fallback).strip().lstrip("#")
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", raw):
        raw = fallback.lstrip("#")
    return raw.upper()


def _resolve_theme(theme: dict | None) -> dict[str, Any]:
    """Theme is fully data-driven (from brand_extract / user) — no hardcoded company packs."""
    return dict(theme or {})


def _as_str_list(value: Any, *, limit: int = 12) -> list[str]:
    """Coerce bullets/steps safely — never iterate a string into characters."""
    if value is None:
        return []
    if isinstance(value, str):
        parts = [ln.strip() for ln in value.replace("\r", "").split("\n") if ln.strip()]
        if len(parts) <= 1 and "•" in value:
            parts = [p.strip() for p in value.split("•") if p.strip()]
        return parts[:limit] if parts else ([value.strip()] if value.strip() else [])
    if isinstance(value, (list, tuple)):
        out: list[str] = []
        for item in value:
            if isinstance(item, str) and item.strip():
                out.append(item.strip())
            elif item is not None:
                out.append(str(item).strip())
            if len(out) >= limit:
                break
        return out
    return [str(value).strip()][:limit]


def _image_px(data: bytes) -> tuple[int, int]:
    try:
        from ai_hub_agents.media_tool import image_dimensions

        dims = image_dimensions(data)
        if dims:
            return dims
    except Exception:  # noqa: BLE001
        pass
    return 0, 0


def _fit_box(
    px_w: int,
    px_h: int,
    box_x: int,
    box_y: int,
    box_w: int,
    box_h: int,
    *,
    align: str = "left",
) -> tuple[int, int, int, int]:
    """Fit image into EMU box preserving aspect ratio; return x,y,w,h."""
    if px_w <= 0 or px_h <= 0:
        return box_x, box_y, box_w, box_h
    scale = min(box_w / px_w, box_h / px_h)
    w = max(1, int(px_w * scale))
    h = max(1, int(px_h * scale))
    if align == "center":
        x = box_x + (box_w - w) // 2
    elif align == "right":
        x = box_x + (box_w - w)
    else:
        x = box_x
    y = box_y + (box_h - h) // 2
    return x, y, w, h


def _register_media(
    registry: list[dict[str, Any]],
    *,
    hub_id: str,
    user_id: str,
    file_id: str | None = None,
    url: str | None = None,
    b64: str | None = None,
    role: str = "image",
    min_px: int = 0,
) -> str | None:
    """Resolve image and append to registry; return relationship id or None."""
    from ai_hub_agents.media_tool import resolve_image

    got = resolve_image(
        hub_id=hub_id,
        user_id=user_id,
        file_id=file_id,
        url=url,
        b64=b64,
        persist=False,
    )
    if not got.get("ok") or not got.get("bytes"):
        return None
    blob = got["bytes"]
    pw = int(got.get("width") or 0)
    ph = int(got.get("height") or 0)
    if pw <= 0 or ph <= 0:
        pw, ph = _image_px(blob)
    # Reject favicon-class logos — they get squashed in chrome (pixel size, not file bytes)
    if role == "logo" and (pw < max(min_px, 64) or ph < max(min_px, 64)):
        return None
    rid = f"rIdImg{len(registry) + 1}"
    ext = got.get("ext") or "png"
    registry.append(
        {
            "rid": rid,
            "ext": ext,
            "filename": f"image{len(registry) + 1}.{ext}",
            "bytes": blob,
            "content_type": got.get("content_type") or ("image/png" if ext == "png" else "image/jpeg"),
            "width": pw,
            "height": ph,
            "role": role,
        }
    )
    return rid


def _shape_pic(sid: int, name: str, embed_rid: str, x: int, y: int, w: int, h: int) -> str:
    return (
        f"<p:pic><p:nvPicPr><p:cNvPr id=\"{sid}\" name=\"{escape(name)}\"/>"
        f"<p:cNvPicPr><a:picLocks noChangeAspect=\"1\"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>"
        f"<p:blipFill><a:blip r:embed=\"{embed_rid}\"/>"
        f"<a:srcRect/><a:stretch><a:fillRect/></a:stretch></p:blipFill>"
        f"<p:spPr><a:xfrm><a:off x=\"{x}\" y=\"{y}\"/><a:ext cx=\"{w}\" cy=\"{h}\"/></a:xfrm>"
        f"<a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom></p:spPr></p:pic>"
    )


def _pic_fit(
    sid: int,
    name: str,
    embed_rid: str,
    media: dict[str, Any],
    box_x: int,
    box_y: int,
    box_w: int,
    box_h: int,
    *,
    align: str = "left",
) -> str:
    x, y, w, h = _fit_box(
        int(media.get("width") or 0),
        int(media.get("height") or 0),
        box_x,
        box_y,
        box_w,
        box_h,
        align=align,
    )
    return _shape_pic(sid, name, embed_rid, x, y, w, h)


def _shape_rect(
    sid: int,
    name: str,
    x: int,
    y: int,
    w: int,
    h: int,
    fill: str | None = None,
    *,
    alpha: int | None = None,
) -> str:
    """alpha: 0–100000 (OOXML), e.g. 25000 ≈ 25% opacity."""
    if fill and alpha is not None:
        fill_xml = (
            f'<a:solidFill><a:srgbClr val="{fill}">'
            f'<a:alpha val="{int(alpha)}"/></a:srgbClr></a:solidFill>'
        )
    elif fill:
        fill_xml = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>'
    else:
        fill_xml = "<a:noFill/>"
    return (
        f"<p:sp><p:nvSpPr><p:cNvPr id=\"{sid}\" name=\"{escape(name)}\"/>"
        f"<p:cNvSpPr/><p:nvPr/></p:nvSpPr>"
        f"<p:spPr><a:xfrm><a:off x=\"{x}\" y=\"{y}\"/><a:ext cx=\"{w}\" cy=\"{h}\"/></a:xfrm>"
        f"<a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom>{fill_xml}"
        f"<a:ln><a:noFill/></a:ln></p:spPr></p:sp>"
    )


def _shape_text(
    sid: int,
    name: str,
    x: int,
    y: int,
    w: int,
    h: int,
    lines: list[tuple[str, int, bool, str]],
    *,
    align: str = "l",
    bullets: bool = False,
) -> str:
    """lines: list of (text, size_hundredths_pt, bold, color_hex)."""
    algn = {"l": "l", "ctr": "ctr", "r": "r"}.get(align, "l")
    paras: list[str] = []
    for text, sz, bold, color in lines:
        t = escape(str(text)[:400])
        b = ' b="1"' if bold else ""
        if bullets:
            ppr = (
                f'<a:pPr algn="{algn}" marL="342900" indent="-342900">'
                f'<a:buFont typeface="Arial"/><a:buChar char="•"/></a:pPr>'
            )
        else:
            ppr = f'<a:pPr algn="{algn}"/>'
        paras.append(
            f"<a:p>{ppr}<a:r><a:rPr lang=\"ru-RU\" sz=\"{sz}\"{b} dirty=\"0\">"
            f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
            f'<a:latin typeface="Arial"/><a:ea typeface="Arial"/>'
            f"</a:rPr><a:t>{t}</a:t></a:r></a:p>"
        )
    if not paras:
        paras.append("<a:p><a:endParaRPr lang=\"ru-RU\"/></a:p>")
    return (
        f"<p:sp><p:nvSpPr><p:cNvPr id=\"{sid}\" name=\"{escape(name)}\"/>"
        f"<p:cNvSpPr txBox=\"1\"/><p:nvPr/></p:nvSpPr>"
        f"<p:spPr><a:xfrm><a:off x=\"{x}\" y=\"{y}\"/><a:ext cx=\"{w}\" cy=\"{h}\"/></a:xfrm>"
        f"<a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>"
        f"<p:txBody><a:bodyPr wrap=\"square\" lIns=\"0\" tIns=\"0\" rIns=\"0\" bIns=\"0\"/>"
        f"<a:lstStyle/>{''.join(paras)}</p:txBody></p:sp>"
    )


def _pptx_bytes(
    title: str,
    slides: list[dict],
    theme: dict | None = None,
    *,
    hub_id: str = "default",
    user_id: str = "system",
    info: dict | None = None,
) -> bytes:
    """Designed OOXML pptx (16:9): dynamic logo/images from URLs, Hub files, or user uploads."""
    theme = _resolve_theme(theme)
    wanted_logo = bool(
        theme.get("logo_file_id") or theme.get("logo_url") or theme.get("logo_b64") or theme.get("logo_base64")
    )
    bg = _hex_rgb(theme.get("background"), "0B1220")
    primary = _hex_rgb(theme.get("primary"), "1E3A5F")
    accent = _hex_rgb(theme.get("accent"), "3B82F6")
    text = _hex_rgb(theme.get("text"), "FFFFFF")
    muted = _hex_rgb(theme.get("muted"), "A1A1AA")
    card = _hex_rgb(theme.get("card"), "111827")
    footer = str(theme.get("footer") or "").strip()
    brand = str(theme.get("brand") or "").strip()

    media_registry: list[dict[str, Any]] = []
    logo_rid = _register_media(
        media_registry,
        hub_id=hub_id,
        user_id=user_id,
        file_id=str(theme.get("logo_file_id") or "") or None,
        url=str(theme.get("logo_url") or "") or None,
        b64=str(theme.get("logo_b64") or theme.get("logo_base64") or "") or None,
        role="logo",
        min_px=64,
    )
    rid_to_media = {m["rid"]: m for m in media_registry}

    # Pre-resolve per-slide images so slide_xml can place them
    slide_image_rids: list[str | None] = []
    for slide in slides or []:
        rid = _register_media(
            media_registry,
            hub_id=hub_id,
            user_id=user_id,
            file_id=str(slide.get("image_file_id") or "") or None,
            url=str(slide.get("image_url") or "") or None,
            b64=str(slide.get("image_b64") or "") or None,
            role="image",
        )
        slide_image_rids.append(rid)
    rid_to_media.update({m["rid"]: m for m in media_registry})

    if not slides:
        slides = [{"title": title or "Slide", "layout": "title", "subtitle": ""}]
        slide_image_rids = [None]

    if slides and not slides[0].get("layout"):
        slides[0]["layout"] = "title"
    if len(slides) > 1 and not slides[-1].get("layout"):
        slides[-1]["layout"] = "closing"

    def chrome(shapes: list[str], nid: int, *, title_slide: bool = False) -> int:
        shapes.append(_shape_rect(nid, "glow", 7800000, 0, 4400000, 6858000, accent, alpha=8000))
        nid += 1
        shapes.append(_shape_rect(nid, "rail", 0, 0, 70000, 6858000, accent))
        nid += 1
        shapes.append(_shape_rect(nid, "topbar", 0, 0, 12192000, 820000, "040A18"))
        nid += 1
        shapes.append(_shape_rect(nid, "topLine", 0, 820000, 12192000, 25000, accent, alpha=60000))
        nid += 1
        if logo_rid and logo_rid in rid_to_media:
            # Fit into header box — never stretch 32×32 favicon into a wide strip
            shapes.append(
                _pic_fit(
                    nid,
                    "Logo",
                    logo_rid,
                    rid_to_media[logo_rid],
                    280000,
                    100000,
                    3600000,
                    620000,
                    align="left",
                )
            )
            nid += 1
        elif brand:
            shapes.append(
                _shape_text(nid, "Brand", 280000, 220000, 4000000, 450000, [(brand, 1800, True, text)])
            )
            nid += 1
        if not title_slide:
            shapes.append(_shape_rect(nid, "bot", 0, 6350000, 12192000, 508000, "040A18"))
            nid += 1
            shapes.append(_shape_rect(nid, "botLine", 0, 6350000, 12192000, 25000, accent, alpha=50000))
            nid += 1
            foot = footer or (f"{brand}" if brand else "")
            if foot:
                shapes.append(
                    _shape_text(
                        nid,
                        "Footer",
                        280000,
                        6480000,
                        9000000,
                        300000,
                        [(foot, 1000, False, muted)],
                    )
                )
                nid += 1
        return nid

    def place_slide_image(
        shapes: list[str],
        nid: int,
        img_rid: str | None,
        placement: str,
        *,
        has_side_text: bool = True,
    ) -> int:
        if not img_rid:
            return nid
        placement = (placement or "side").lower().strip()
        media = rid_to_media.get(img_rid) or {"width": 0, "height": 0}
        if placement == "background":
            shapes.append(
                _pic_fit(nid, "HeroBg", img_rid, media, 0, 0, 12192000, 6858000, align="center")
            )
            nid += 1
            shapes.append(_shape_rect(nid, "Dim", 0, 0, 12192000, 6858000, bg, alpha=45000))
            nid += 1
        elif placement == "hero":
            shapes.append(
                _pic_fit(
                    nid, "Hero", img_rid, media, 600000, 1800000, 11000000, 4000000, align="center"
                )
            )
            nid += 1
        else:  # side
            if has_side_text:
                shapes.append(
                    _pic_fit(
                        nid, "Side", img_rid, media, 7000000, 1600000, 4600000, 4200000, align="center"
                    )
                )
            else:
                shapes.append(
                    _pic_fit(
                        nid, "Side", img_rid, media, 600000, 1600000, 11000000, 4200000, align="center"
                    )
                )
            nid += 1
        return nid

    def slide_xml(idx: int, slide: dict, img_rid: str | None) -> tuple[str, list[str]]:
        """Return (xml, list of rIds used on this slide)."""
        layout = str(slide.get("layout") or "bullets").lower().strip()
        st = str(slide.get("title") or f"Slide {idx}")
        sub = str(slide.get("subtitle") or slide.get("body") or "").strip()
        bullets = _as_str_list(slide.get("bullets"), limit=7)
        steps = _as_str_list(slide.get("steps"), limit=6)
        left = _as_str_list(slide.get("left"), limit=5)
        right = _as_str_list(slide.get("right"), limit=5)
        placement = str(slide.get("image_placement") or "side")
        if not bullets and sub and layout in {"bullets", "section"}:
            bullets = _as_str_list(sub, limit=6)
        if not steps and bullets and layout == "steps":
            steps = bullets

        used_rids: list[str] = []
        if logo_rid:
            used_rids.append(logo_rid)
        if img_rid:
            used_rids.append(img_rid)
        # Keep rid_to_media in sync after slide image registration
        rid_to_media.update({m["rid"]: m for m in media_registry})

        shapes: list[str] = [
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>',
            "<p:grpSpPr/>",
        ]
        nid = 2
        if img_rid and placement == "background":
            nid = place_slide_image(shapes, nid, img_rid, "background")
        else:
            shapes.append(_shape_rect(nid, "bg", 0, 0, 12192000, 6858000, bg))
            nid += 1
        nid = chrome(shapes, max(nid, 10), title_slide=(layout == "title"))

        if layout == "title":
            text_w = 6200000 if (img_rid and placement == "side") else 8200000
            shapes.append(_shape_rect(nid, "heroWash", 0, 1400000, 12192000, 4200000, primary, alpha=40000))
            nid += 1
            card_w = 5600000 if (img_rid and placement == "side") else 9000000
            shapes.append(_shape_rect(nid, "heroCard", 600000, 2000000, card_w, 2800000, card))
            nid += 1
            shapes.append(_shape_rect(nid, "heroAccent", 600000, 2000000, 80000, 2800000, accent))
            nid += 1
            shapes.append(
                _shape_text(
                    nid,
                    "Title",
                    900000,
                    2300000,
                    text_w,
                    1400000,
                    [(st, 4000, True, text)],
                    align="l",
                )
            )
            nid += 1
            if sub:
                shapes.append(
                    _shape_text(
                        nid,
                        "Sub",
                        900000,
                        3800000,
                        text_w,
                        700000,
                        [(sub, 1700, False, muted)],
                    )
                )
                nid += 1
            foot = footer or ""
            if foot:
                shapes.append(
                    _shape_text(
                        nid,
                        "Tag",
                        900000,
                        4550000,
                        text_w,
                        350000,
                        [(foot, 1100, False, accent)],
                    )
                )
                nid += 1
            if img_rid and placement != "background":
                nid = place_slide_image(shapes, nid, img_rid, placement, has_side_text=True)
            shapes.append(_shape_rect(nid, "bot", 0, 6350000, 12192000, 508000, "040A18"))
            nid += 1
        elif layout == "image":
            shapes.append(
                _shape_text(
                    nid,
                    "Title",
                    700000,
                    1000000,
                    10500000,
                    600000,
                    [(st, 2600, True, text)],
                )
            )
            nid += 1
            cap = str(slide.get("caption") or sub or "").strip()
            if img_rid:
                nid = place_slide_image(
                    shapes, nid, img_rid, placement if placement != "side" else "hero"
                )
            if cap:
                shapes.append(
                    _shape_text(
                        nid,
                        "Cap",
                        700000,
                        5900000,
                        10500000,
                        400000,
                        [(cap, 1400, False, muted)],
                    )
                )
                nid += 1
        elif layout == "section":
            shapes.append(
                _shape_text(
                    nid,
                    "Section",
                    700000,
                    2400000,
                    10000000,
                    1200000,
                    [(st, 3600, True, text)],
                )
            )
            nid += 1
            shapes.append(_shape_rect(nid, "line", 700000, 3800000, 2800000, 50000, accent))
            if sub:
                nid += 1
                shapes.append(
                    _shape_text(
                        nid,
                        "Sub",
                        700000,
                        4100000,
                        10000000,
                        900000,
                        [(sub, 1800, False, muted)],
                    )
                )
        elif layout == "quote":
            q = sub or (bullets[0] if bullets else st)
            shapes.append(
                _shape_text(
                    nid,
                    "Quote",
                    1000000,
                    2200000,
                    10000000,
                    2200000,
                    [(f"“{q}”", 2800, True, text)],
                    align="ctr",
                )
            )
            nid += 1
            shapes.append(
                _shape_text(
                    nid,
                    "Attr",
                    1000000,
                    4600000,
                    10000000,
                    600000,
                    [(st, 1600, False, muted)],
                    align="ctr",
                )
            )
        elif layout == "two_col":
            shapes.append(
                _shape_text(
                    nid,
                    "Title",
                    700000,
                    1000000,
                    10500000,
                    600000,
                    [(st, 2600, True, text)],
                )
            )
            nid += 1
            shapes.append(_shape_rect(nid, "cardL", 500000, 1750000, 5300000, 4200000, card))
            nid += 1
            shapes.append(_shape_rect(nid, "accL", 500000, 1750000, 70000, 4200000, accent))
            nid += 1
            shapes.append(_shape_rect(nid, "cardR", 6400000, 1750000, 5200000, 4200000, card))
            nid += 1
            shapes.append(_shape_rect(nid, "accR", 6400000, 1750000, 70000, 4200000, accent))
            nid += 1
            left_lines = [(x, 1500, False, text) for x in (left or bullets[:3] or ["—"])]
            right_lines = [(x, 1500, False, text) for x in (right or bullets[3:] or ["—"])]
            shapes.append(
                _shape_text(nid, "Left", 750000, 2050000, 4700000, 3600000, left_lines, bullets=True)
            )
            nid += 1
            shapes.append(
                _shape_text(nid, "Right", 6650000, 2050000, 4600000, 3600000, right_lines, bullets=True)
            )
        elif layout == "steps":
            shapes.append(
                _shape_text(
                    nid,
                    "Title",
                    700000,
                    1000000,
                    10500000,
                    600000,
                    [(st, 2600, True, text)],
                )
            )
            nid += 1
            shapes.append(_shape_rect(nid, "underline", 700000, 1600000, 2400000, 40000, accent))
            nid += 1
            items = steps or bullets or ([sub] if sub else ["—"])
            if len(items) > 1:
                shapes.append(
                    _shape_rect(
                        nid,
                        "vline",
                        980000,
                        1950000,
                        30000,
                        min(4200000, (len(items) - 1) * 780000),
                        accent,
                        alpha=40000,
                    )
                )
                nid += 1
            y0 = 1800000
            for i, step in enumerate(items[:5], start=1):
                y = y0 + (i - 1) * 800000
                shapes.append(_shape_rect(nid, f"row{i}", 1400000, y, 9800000, 700000, card))
                nid += 1
                shapes.append(_shape_rect(nid, f"nbg{i}", 700000, y + 80000, 560000, 540000, accent))
                nid += 1
                shapes.append(
                    _shape_text(
                        nid,
                        f"n{i}",
                        700000,
                        y + 180000,
                        560000,
                        400000,
                        [(str(i), 2000, True, text)],
                        align="ctr",
                    )
                )
                nid += 1
                shapes.append(
                    _shape_text(
                        nid,
                        f"s{i}",
                        1600000,
                        y + 160000,
                        9200000,
                        450000,
                        [(step, 1600, False, text)],
                    )
                )
                nid += 1
        elif layout == "closing":
            shapes.append(_shape_rect(nid, "closeCard", 1500000, 2000000, 9000000, 2800000, card))
            nid += 1
            shapes.append(_shape_rect(nid, "closeAcc", 1500000, 2000000, 80000, 2800000, accent))
            nid += 1
            shapes.append(
                _shape_text(
                    nid,
                    "Title",
                    1900000,
                    2400000,
                    8200000,
                    1000000,
                    [(st, 3400, True, text)],
                    align="ctr",
                )
            )
            nid += 1
            cta = sub or (bullets[0] if bullets else "Спасибо")
            shapes.append(
                _shape_text(
                    nid,
                    "CTA",
                    1900000,
                    3600000,
                    8200000,
                    800000,
                    [(cta, 1800, False, accent)],
                    align="ctr",
                )
            )
        else:  # bullets — shrink body when side image present
            shapes.append(
                _shape_text(
                    nid,
                    "Title",
                    700000,
                    1000000,
                    10500000,
                    600000,
                    [(st, 2600, True, text)],
                )
            )
            nid += 1
            shapes.append(_shape_rect(nid, "underline", 700000, 1600000, 2400000, 40000, accent))
            nid += 1
            side = bool(img_rid and placement == "side")
            body_w = 6200000 if side else 11200000
            text_w = 5600000 if side else 10200000
            shapes.append(_shape_rect(nid, "bodyCard", 500000, 1850000, body_w, 4100000, card))
            nid += 1
            shapes.append(_shape_rect(nid, "bodyAcc", 500000, 1850000, 70000, 4100000, accent))
            nid += 1
            bl_lines = [(b, 1700, False, text) for b in (bullets or ([sub] if sub else ["—"]))]
            shapes.append(
                _shape_text(
                    nid,
                    "Body",
                    850000,
                    2100000,
                    text_w,
                    3600000,
                    bl_lines,
                    bullets=True,
                )
            )
            nid += 1
            if img_rid and placement != "background":
                nid = place_slide_image(shapes, nid, img_rid, placement, has_side_text=True)

        shapes.append(
            _shape_text(
                90,
                "Page",
                10800000,
                6480000,
                1000000,
                300000,
                [(f"{idx}/{len(slides)}", 1000, False, muted)],
                align="r",
            )
        )

        xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            f"<p:cSld><p:spTree>{''.join(shapes)}</p:spTree></p:cSld>"
            "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>"
        )
        return xml, used_rids

    slide_payloads: list[tuple[str, list[str]]] = []
    for i, slide in enumerate(slides):
        img_rid = slide_image_rids[i] if i < len(slide_image_rids) else None
        slide_payloads.append(slide_xml(i + 1, slide, img_rid))

    ext_cts = {
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "gif": "image/gif",
        "webp": "image/webp",
    }
    used_exts = {m["ext"] for m in media_registry}

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        defaults = (
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
        )
        for ext in sorted(used_exts):
            defaults += f'<Default Extension="{ext}" ContentType="{ext_cts.get(ext, "image/png")}"/>'
        z.writestr(
            "[Content_Types].xml",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                + defaults
                + '<Override PartName="/ppt/presentation.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
                + "".join(
                    f'<Override PartName="/ppt/slides/slide{i}.xml" '
                    f'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
                    for i in range(1, len(slides) + 1)
                )
                + "</Types>"
            ),
        )
        z.writestr(
            "_rels/.rels",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
                'Target="ppt/presentation.xml"/></Relationships>'
            ),
        )
        slide_rels = "".join(
            f'<Relationship Id="rId{i}" '
            f'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" '
            f'Target="slides/slide{i}.xml"/>'
            for i in range(1, len(slides) + 1)
        )
        z.writestr(
            "ppt/_rels/presentation.xml.rels",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f"{slide_rels}</Relationships>"
            ),
        )
        sld_ids = "".join(
            f'<p:sldId id="{255 + i}" r:id="rId{i}"/>' for i in range(1, len(slides) + 1)
        )
        z.writestr(
            "ppt/presentation.xml",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
                'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'saveSubsetFonts="1">'
                f"<p:sldIdLst>{sld_ids}</p:sldIdLst>"
                '<p:sldSz cx="12192000" cy="6858000"/>'
                '<p:notesSz cx="6858000" cy="9144000"/>'
                "</p:presentation>"
            ),
        )
        rid_to_file = {m["rid"]: m for m in media_registry}
        for m in media_registry:
            z.writestr(f"ppt/media/{m['filename']}", m["bytes"])
        for i, (xml, used) in enumerate(slide_payloads, start=1):
            z.writestr(f"ppt/slides/slide{i}.xml", xml)
            rels = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            )
            for rid in used:
                m = rid_to_file.get(rid)
                if not m:
                    continue
                rels += (
                    f'<Relationship Id="{rid}" '
                    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
                    f'Target="../media/{m["filename"]}"/>'
                )
            rels += "</Relationships>"
            z.writestr(f"ppt/slides/_rels/slide{i}.xml.rels", rels)
    out = buf.getvalue()
    if info is not None:
        info.update(
            {
                "logo_embedded": bool(logo_rid),
                "logo_wanted": wanted_logo,
                "logo_rejected_tiny": wanted_logo and not logo_rid,
                "media_count": len(media_registry),
                "slide_count": len(slides),
            }
        )
    return out


def _w_t(text: str) -> str:
    return escape(str(text)[:4000])


def _w_p(style: str | None, text: str, *, bold: bool = False, sz: int | None = None, align: str | None = None) -> str:
    ppr_bits: list[str] = []
    if style:
        ppr_bits.append(f'<w:pStyle w:val="{style}"/>')
    if align:
        ppr_bits.append(f'<w:jc w:val="{align}"/>')
    ppr = f"<w:pPr>{''.join(ppr_bits)}</w:pPr>" if ppr_bits else ""
    rpr = ""
    if bold or sz:
        parts = []
        if bold:
            parts.append("<w:b/>")
        if sz:
            parts.append(f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>')
        rpr = f"<w:rPr>{''.join(parts)}</w:rPr>"
    return f"<w:p>{ppr}<w:r>{rpr}<w:t xml:space=\"preserve\">{_w_t(text)}</w:t></w:r></w:p>"


def _docx_styles_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
        "<w:name w:val=\"Normal\"/>"
        "<w:qFormat/>"
        "<w:rPr><w:rFonts w:ascii=\"Times New Roman\" w:hAnsi=\"Times New Roman\"/>"
        "<w:sz w:val=\"24\"/><w:szCs w:val=\"24\"/></w:rPr>"
        "<w:pPr><w:spacing w:line=\"360\" w:lineRule=\"auto\"/>"
        "<w:ind w:firstLine=\"708\"/></w:pPr></w:style>"
        '<w:style w:type="paragraph" w:styleId="Title">'
        "<w:name w:val=\"Title\"/><w:basedOn w:val=\"Normal\"/><w:qFormat/>"
        "<w:pPr><w:jc w:val=\"center\"/><w:ind w:firstLine=\"0\"/>"
        "<w:spacing w:before=\"200\" w:after=\"200\"/></w:pPr>"
        "<w:rPr><w:b/><w:sz w:val=\"32\"/><w:szCs w:val=\"32\"/></w:rPr></w:style>"
        '<w:style w:type="paragraph" w:styleId="Heading1">'
        "<w:name w:val=\"heading 1\"/><w:basedOn w:val=\"Normal\"/><w:qFormat/>"
        "<w:pPr><w:ind w:firstLine=\"0\"/><w:spacing w:before=\"240\" w:after=\"120\"/></w:pPr>"
        "<w:rPr><w:b/><w:sz w:val=\"28\"/><w:szCs w:val=\"28\"/></w:rPr></w:style>"
        '<w:style w:type="paragraph" w:styleId="Heading2">'
        "<w:name w:val=\"heading 2\"/><w:basedOn w:val=\"Normal\"/><w:qFormat/>"
        "<w:pPr><w:ind w:firstLine=\"0\"/><w:spacing w:before=\"200\" w:after=\"100\"/></w:pPr>"
        "<w:rPr><w:b/><w:sz w:val=\"26\"/><w:szCs w:val=\"26\"/></w:rPr></w:style>"
        "</w:styles>"
    )


def _docx_sect_pr(*, gost: bool = False) -> str:
    # A4: 11906 x 16838 twips; GOST-ish margins L=30mm R/T/B≈20mm
    if gost:
        return (
            "<w:sectPr>"
            '<w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1701" '
            'w:header="708" w:footer="708" w:gutter="0"/>'
            "<w:pgNumType w:start=\"1\"/>"
            "</w:sectPr>"
        )
    return (
        "<w:sectPr>"
        '<w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134"/>'
        "</w:sectPr>"
    )


def _pack_docx(body_inner: str, *, gost: bool = False) -> bytes:
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_inner}{_docx_sect_pr(gost=gost)}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "[Content_Types].xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                '<Default Extension="xml" ContentType="application/xml"/>'
                '<Override PartName="/word/document.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                '<Override PartName="/word/styles.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                "</Types>"
            ),
        )
        z.writestr(
            "_rels/.rels",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
                'Target="word/document.xml"/></Relationships>'
            ),
        )
        z.writestr(
            "word/_rels/document.xml.rels",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
                'Target="styles.xml"/></Relationships>'
            ),
        )
        z.writestr("word/styles.xml", _docx_styles_xml())
        z.writestr("word/document.xml", document)
    return buf.getvalue()


def _docx_bytes(title: str, sections: list[dict], content: str | None = None) -> bytes:
    parts: list[str] = []
    if title:
        parts.append(_w_p("Title", title, bold=True, sz=32, align="center"))
    if content:
        for line in content.splitlines() or [""]:
            parts.append(_w_p("Normal", line))
    for sec in sections or []:
        h = str(sec.get("heading") or "").strip()
        if h:
            parts.append(_w_p("Heading1", h, bold=True, sz=28))
        for p in sec.get("paragraphs") or []:
            parts.append(_w_p("Normal", str(p)))
    return _pack_docx("".join(parts), gost=False)


def _gost_docx_bytes(
    title: str,
    sections: list[dict],
    meta: dict | None = None,
    content: str | None = None,
) -> bytes:
    """GOST 7.32–oriented Word: A4, margins, title page fields, numbered body headings."""
    meta = dict(meta or {})
    org = str(meta.get("org") or meta.get("organization") or "").strip()
    doc_title = str(meta.get("title") or title or "Документ").strip()
    subtitle = str(meta.get("subtitle") or "").strip()
    city = str(meta.get("city") or "").strip()
    year = str(meta.get("year") or "").strip()
    parts: list[str] = []
    # Title page
    for _ in range(4):
        parts.append(_w_p("Normal", ""))
    if org:
        parts.append(_w_p("Normal", org, align="center"))
        parts.append(_w_p("Normal", ""))
    parts.append(_w_p("Title", doc_title, bold=True, sz=32, align="center"))
    if subtitle:
        parts.append(_w_p("Normal", subtitle, align="center"))
    parts.append(_w_p("Normal", ""))
    parts.append(_w_p("Normal", "Пояснительная записка / инструкция", align="center"))
    for _ in range(6):
        parts.append(_w_p("Normal", ""))
    foot = " ".join(x for x in (city, year) if x) or year or city
    if foot:
        parts.append(_w_p("Normal", foot, align="center"))
    parts.append(_w_p("Normal", ""))
    # Body
    if content:
        parts.append(_w_p("Heading1", "1 Содержание документа", bold=True, sz=28))
        for line in content.splitlines() or [""]:
            if line.strip():
                parts.append(_w_p("Normal", line))
    for i, sec in enumerate(sections or [], start=1):
        h = str(sec.get("heading") or f"Раздел {i}").strip()
        # Avoid double numbering if model already numbered
        heading = h if re.match(r"^\d+", h) else f"{i} {h}"
        parts.append(_w_p("Heading1", heading, bold=True, sz=28))
        for p in sec.get("paragraphs") or []:
            parts.append(_w_p("Normal", str(p)))
    return _pack_docx("".join(parts), gost=True)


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

    pptx_info: dict[str, Any] = {}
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
        text = content if content is not None else f"# {title}\n"
        if fmt == "md" and title and not text.lstrip().startswith("#"):
            text = f"# {title}\n\n{text}"
        data = text.encode("utf-8")

    fname = _safe_filename(filename or title, fmt)
    meta = save_bytes(
        hub_id=hub_id,
        user_id=user_id,
        data=data,
        filename=fname,
        content_type=ctype_map[fmt],
        source="doc_create",
    )
    text = f"Created {meta['filename']} ({meta['size']} bytes), file_id={meta['id']}"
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
        "file_id": meta["id"],
        "filename": meta["filename"],
        "content_type": meta["content_type"],
        "size": meta["size"],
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
        from pathlib import Path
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
