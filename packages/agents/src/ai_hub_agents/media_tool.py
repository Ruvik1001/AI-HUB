"""Fetch / resolve images for decks: URLs, Hub file_ids, user uploads (SSRF-safe)."""

from __future__ import annotations

import base64
import io
import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from ai_hub_agents.files_store import load_bytes, save_bytes
from ai_hub_agents.web_tool import _host_allowed

MAX_IMAGE_BYTES = 8_000_000
TIMEOUT = 30.0
_IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg")


class _AssetHunter(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.icons: list[str] = []
        self.og: list[str] = []
        self.logos: list[str] = []
        self.colors: list[str] = []
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ANN001
        ad = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title":
            self._in_title = True
        if tag == "meta":
            prop = (ad.get("property") or ad.get("name") or "").lower()
            content = ad.get("content") or ""
            if prop in {"og:image", "twitter:image", "og:image:url"} and content:
                self.og.append(content)
            if prop == "theme-color" and content.startswith("#"):
                self.colors.append(content)
        if tag == "link":
            rel = (ad.get("rel") or "").lower()
            href = ad.get("href") or ""
            if href and any(x in rel for x in ("icon", "apple-touch-icon", "shortcut")):
                self.icons.append(href)
        if tag == "img":
            src = ad.get("src") or ad.get("data-src") or ""
            alt = (ad.get("alt") or "").lower()
            cls = (ad.get("class") or "").lower()
            iid = (ad.get("id") or "").lower()
            blob = f"{alt} {cls} {iid} {src}".lower()
            if src and any(k in blob for k in ("logo", "brand", "logotype", "site-header")):
                self.logos.append(src)

    def handle_data(self, data: str) -> None:
        if self._in_title and data.strip() and not self.title:
            self.title = data.strip()[:120]

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False


def image_dimensions(data: bytes) -> tuple[int, int] | None:
    """Width/height without requiring Pillow (PNG/JPEG headers first)."""
    if not data:
        return None
    # PNG IHDR
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        w = int.from_bytes(data[16:20], "big")
        h = int.from_bytes(data[20:24], "big")
        if w > 0 and h > 0:
            return w, h
    # JPEG SOF0/2
    if len(data) > 4 and data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in {0xC0, 0xC1, 0xC2}:  # SOF
                h = int.from_bytes(data[i + 5 : i + 7], "big")
                w = int.from_bytes(data[i + 7 : i + 9], "big")
                if w > 0 and h > 0:
                    return w, h
                break
            if marker == 0xD9:
                break
            if marker == 0x01 or marker == 0xFF or (0xD0 <= marker <= 0xD9):
                i += 2
                continue
            if i + 4 > len(data):
                break
            seg_len = int.from_bytes(data[i + 2 : i + 4], "big")
            i += 2 + seg_len
    try:
        from PIL import Image

        im = Image.open(io.BytesIO(data))
        return int(im.size[0]), int(im.size[1])
    except Exception:  # noqa: BLE001
        return None


def _rasterize_svg(data: bytes) -> bytes | None:
    """Best-effort SVG → PNG (optional deps)."""
    try:
        import cairosvg  # type: ignore

        return cairosvg.svg2png(bytestring=data, output_width=1200)
    except Exception:  # noqa: BLE001
        pass
    try:
        from wand.image import Image as WandImage  # type: ignore

        with WandImage(blob=data, format="svg") as img:
            img.format = "png"
            return img.make_blob()
    except Exception:  # noqa: BLE001
        pass
    try:
        from playwright.sync_api import sync_playwright

        svg = data.decode("utf-8", errors="replace")
        html = (
            "<!DOCTYPE html><html><head><meta charset='utf-8'><style>"
            "html,body{margin:0;background:transparent}"
            ".w{display:flex;align-items:center;justify-content:flex-start;"
            "padding:12px 20px;width:640px;height:160px;box-sizing:border-box}"
            "svg{width:560px;height:auto;display:block}"
            "</style></head><body><div class='w'>"
            f"{svg}</div></body></html>"
        )
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(
                viewport={"width": 640, "height": 160},
                device_scale_factor=2,
            )
            page.set_content(html, wait_until="load")
            png = page.locator(".w").screenshot(type="png", omit_background=True)
            browser.close()
            return png
    except Exception:  # noqa: BLE001
        return None


def _normalize_image_bytes(data: bytes, content_type: str = "") -> tuple[bytes, str]:
    """Return PNG/JPEG bytes suitable for pptx (SVG rejected unless convertible)."""
    ctype = (content_type or "").split(";")[0].strip().lower()
    if ctype in {"image/png", "image/jpeg", "image/jpg"}:
        ext = "png" if "png" in ctype else "jpg"
        return data, ext
    if ctype == "image/webp" or data[:4] == b"RIFF":
        try:
            from PIL import Image

            im = Image.open(io.BytesIO(data)).convert("RGBA")
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            return buf.getvalue(), "png"
        except Exception:  # noqa: BLE001
            pass
    if ctype in {"image/svg+xml", "text/plain", "image/svg"} or data.lstrip().startswith(b"<svg") or b"<svg" in data[:200]:
        png = _rasterize_svg(data)
        if png:
            return png, "png"
        return data, "svg"
    # sniff
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return data, "png"
    if data[:2] == b"\xff\xd8":
        return data, "jpg"
    try:
        from PIL import Image

        im = Image.open(io.BytesIO(data)).convert("RGBA")
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue(), "png"
    except Exception:  # noqa: BLE001
        return data, "bin"


def fetch_image(url: str) -> dict[str, Any]:
    """SSRF-hardened image download."""
    url = (url or "").strip()
    if not url:
        return {"ok": False, "error": "url required"}
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return {"ok": False, "error": "only http(s)"}
    ok, reason = _host_allowed(parsed.hostname or "")
    if not ok:
        return {"ok": False, "error": reason, "url": url}
    try:
        with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
            resp = client.get(url, headers={"User-Agent": "AI-Hub-Media/1.0"})
        if resp.status_code >= 400:
            return {"ok": False, "error": f"HTTP {resp.status_code}", "url": url}
        data = resp.content[: MAX_IMAGE_BYTES + 1]
        if len(data) > MAX_IMAGE_BYTES:
            return {"ok": False, "error": "image too large", "url": url}
        ctype = resp.headers.get("content-type", "")
        blob, ext = _normalize_image_bytes(data, ctype)
        if ext == "svg":
            return {
                "ok": False,
                "error": "svg needs raster alternative — try another candidate",
                "url": url,
                "svg": True,
            }
        if ext == "bin":
            return {"ok": False, "error": "unsupported image type", "url": url}
        dims = image_dimensions(blob)
        return {
            "ok": True,
            "url": url,
            "bytes": blob,
            "ext": ext,
            "content_type": "image/png" if ext == "png" else "image/jpeg",
            "size": len(blob),
            "width": dims[0] if dims else None,
            "height": dims[1] if dims else None,
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "url": url}


def resolve_image(
    *,
    hub_id: str,
    user_id: str,
    file_id: str | None = None,
    url: str | None = None,
    b64: str | None = None,
    persist: bool = False,
    filename: str = "image.png",
) -> dict[str, Any]:
    """Resolve image from Hub file, URL, or base64 into bytes (+ optional save)."""
    if file_id:
        packed = load_bytes(hub_id, user_id, str(file_id))
        if not packed:
            return {"ok": False, "error": f"file_id not found: {file_id}"}
        meta, data = packed
        blob, ext = _normalize_image_bytes(data, meta.get("content_type") or "")
        if ext in {"svg", "bin"}:
            return {"ok": False, "error": "file is not a raster image", "file_id": file_id}
        dims = image_dimensions(blob)
        return {
            "ok": True,
            "bytes": blob,
            "ext": ext,
            "content_type": "image/png" if ext == "png" else "image/jpeg",
            "file_id": file_id,
            "filename": meta.get("filename") or filename,
            "size": len(blob),
            "width": dims[0] if dims else None,
            "height": dims[1] if dims else None,
        }
    if b64:
        raw = b64.strip()
        if "," in raw and raw.lower().startswith("data:"):
            raw = raw.split(",", 1)[1]
        try:
            data = base64.b64decode(raw)
        except Exception:  # noqa: BLE001
            return {"ok": False, "error": "invalid base64"}
        blob, ext = _normalize_image_bytes(data, "")
        if ext in {"svg", "bin"}:
            return {"ok": False, "error": "unsupported image payload"}
        dims = image_dimensions(blob)
        out: dict[str, Any] = {
            "ok": True,
            "bytes": blob,
            "ext": ext,
            "content_type": "image/png" if ext == "png" else "image/jpeg",
            "size": len(blob),
            "width": dims[0] if dims else None,
            "height": dims[1] if dims else None,
        }
        if persist:
            meta = save_bytes(
                hub_id=hub_id,
                user_id=user_id,
                data=blob,
                filename=filename if filename.endswith(ext) else f"{filename}.{ext}",
                content_type=out["content_type"],
                source="media_b64",
            )
            out["file_id"] = meta["id"]
        return out
    if url:
        got = fetch_image(url)
        if not got.get("ok"):
            return got
        out = {
            "ok": True,
            "bytes": got["bytes"],
            "ext": got["ext"],
            "content_type": got["content_type"],
            "url": url,
            "size": got["size"],
            "width": got.get("width"),
            "height": got.get("height"),
        }
        if persist:
            meta = save_bytes(
                hub_id=hub_id,
                user_id=user_id,
                data=got["bytes"],
                filename=filename if "." in filename else f"fetch.{got['ext']}",
                content_type=got["content_type"],
                source="media_url",
                extra_meta={"source_url": url},
            )
            out["file_id"] = meta["id"]
        return out
    return {"ok": False, "error": "provide file_id, url, or b64"}


def brand_extract(
    url: str,
    *,
    hub_id: str,
    user_id: str,
    max_logos: int = 4,
) -> dict[str, Any]:
    """Scrape a site for logo candidates + color hints; save rasters to Hub files."""
    url = (url or "").strip()
    if not url:
        return {"ok": False, "error": "url required"}
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return {"ok": False, "error": "only http(s)"}
    ok, reason = _host_allowed(parsed.hostname or "")
    if not ok:
        return {"ok": False, "error": reason}
    try:
        with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
            resp = client.get(url, headers={"User-Agent": "AI-Hub-Media/1.0"})
        html = resp.text[:800_000]
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "url": url}

    hunter = _AssetHunter()
    try:
        hunter.feed(html)
        hunter.close()
    except Exception:  # noqa: BLE001
        pass
    colors = list(dict.fromkeys(hunter.colors + re.findall(r"#[0-9A-Fa-f]{6}", html)[:30]))
    # Heuristic theme from common dark/light
    theme_guess: dict[str, str] = {}
    if colors:
        # prefer saturated blues/cyans as accent; dark as background
        dark = next((c for c in colors if c.lower() in {"#000000", "#0a0a0a"} or c[1:3] < "30"), None)
        bright = next((c for c in colors if c.lower()[5:7] > "c0" or "ff" in c.lower()[1:3]), None)
        mid = next((c for c in colors if c not in {dark, bright}), colors[0])
        if dark:
            theme_guess["background"] = dark.lstrip("#")
        if mid:
            theme_guess["primary"] = mid.lstrip("#")
            theme_guess["accent"] = mid.lstrip("#")
        theme_guess["text"] = "FFFFFF" if dark else "0B1220"
        theme_guess["muted"] = "A1A1AA"
        theme_guess["card"] = theme_guess.get("background", "0C1C30")

    ordered: list[str] = []
    # Prefer explicit logo/img candidates; icons/favicons last
    for bucket in (hunter.logos, hunter.og, hunter.icons):
        for href in bucket:
            abs_url = urljoin(url, href)
            if abs_url not in ordered:
                ordered.append(abs_url)
    # Common brand asset paths (CRA / static sites / WordPress)
    base = f"{parsed.scheme}://{parsed.netloc}"
    for path in (
        "/logo192.png",
        "/logo512.png",
        "/logo.png",
        "/logo.svg",
        "/logo.webp",
        "/images/logo.png",
        "/img/logo.png",
        "/assets/logo.png",
        "/assets/images/logo.png",
        "/static/logo.png",
        "/static/media/logo.svg",
        "/static/media/logo.png",
        "/wp-content/uploads/logo.png",
    ):
        cand = urljoin(base + "/", path.lstrip("/"))
        if cand not in ordered:
            ordered.append(cand)

    # SPA shell: crawl JS bundles for hashed /static/media/logo.* and image assets
    try:
        script_srcs = re.findall(r"""<script[^>]+src=["']([^"']+)["']""", html, flags=re.I)
        with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
            for src in script_srcs[:6]:
                js_url = urljoin(url, src)
                ok_h, _ = _host_allowed(urlparse(js_url).hostname or "")
                if not ok_h:
                    continue
                try:
                    js_body = client.get(js_url, headers={"User-Agent": "AI-Hub-Media/1.0"}).text[:1_200_000]
                except Exception:  # noqa: BLE001
                    continue
                for rel in re.findall(
                    r"""(?:static/media/|/_next/static/media/|/assets/)[A-Za-z0-9._\-/]+\.(?:png|jpe?g|webp|svg)""",
                    js_body,
                    flags=re.I,
                ):
                    abs_u = urljoin(base + "/", rel.lstrip("/"))
                    low = abs_u.lower()
                    if any(k in low for k in ("logo", "brand", "wordmark", "logotype")):
                        if abs_u not in ordered:
                            ordered.insert(0, abs_u)
                    elif abs_u not in ordered:
                        ordered.append(abs_u)
    except Exception:  # noqa: BLE001
        pass

    def _score_candidate(cand: str, got: dict[str, Any]) -> float:
        w = int(got.get("width") or 0)
        h = int(got.get("height") or 0)
        size = int(got.get("size") or 0)
        if w < 64 or h < 64:
            return -1.0  # favicon-class — reject
        low = cand.lower()
        # Base: prefer readable size, but don't let huge photos beat real logos
        score = float(min(w, h, 512)) + min(size, 200_000) / 8000.0
        if "favicon" in low or low.endswith(".ico"):
            score -= 800
        if any(
            k in low
            for k in (
                "hero",
                "banner",
                "sector",
                "team-",
                "avatar",
                "project-",
                "manager",
                "bg.",
                "background",
                "photo",
            )
        ):
            score -= 600  # decorative photos ≠ logo
        if re.search(r"/logo\d*\.(png|jpe?g|webp|svg)", low) or "/logo." in low:
            score += 900  # logo192/logo512/logo.png
        if any(k in low for k in ("logo", "brand", "logotype", "wordmark")):
            score += 400
        # Wordmarks (wide) are better chrome logos than squares
        if w > 0 and h > 0 and (w / max(h, 1)) >= 2.0 and w >= 120:
            score += 250
        if "apple-touch" in low:
            score += 30
        return score

    scored: list[tuple[float, str, dict[str, Any]]] = []
    for cand in ordered[:40]:
        if cand.lower().endswith(".ico"):
            continue
        got = fetch_image(cand)
        if not got.get("ok"):
            continue
        sc = _score_candidate(cand, got)
        if sc < 0:
            continue
        scored.append((sc, cand, got))
    scored.sort(key=lambda x: x[0], reverse=True)

    logos: list[dict] = []
    for sc, cand, got in scored:
        if len(logos) >= max_logos:
            break
        meta = save_bytes(
            hub_id=hub_id,
            user_id=user_id,
            data=got["bytes"],
            filename=f"brand-logo-{len(logos)+1}.{got['ext']}",
            content_type=got["content_type"],
            source="brand_extract",
            extra_meta={
                "source_url": cand,
                "page_url": url,
                "width": got.get("width"),
                "height": got.get("height"),
                "score": sc,
            },
        )
        logos.append(
            {
                "file_id": meta["id"],
                "url": cand,
                "size": meta["size"],
                "width": got.get("width"),
                "height": got.get("height"),
                "score": round(sc, 1),
                "content_type": meta["content_type"],
                "filename": meta["filename"],
            }
        )

    brand_name = hunter.title.split("|")[0].split("—")[0].split("-")[0].strip()[:60]
    return {
        "ok": True,
        "url": url,
        "brand_name": brand_name or parsed.hostname,
        "theme_guess": theme_guess,
        "logo_file_id": logos[0]["file_id"] if logos else None,
        "logos": logos,
        "color_samples": colors[:12],
        "rejected_note": (
            None
            if logos
            else "No usable logo ≥64px found — do not invent one; use brand text in chrome or ask user for logo file."
        ),
        "hint": (
            "Use logo_file_id in doc_create theme.logo_file_id (never a favicon). "
            "merge theme_guess into theme colors. Pick another logos[].file_id if first is wrong."
        ),
    }


def media_search(
    query: str,
    *,
    hub_id: str,
    user_id: str,
    limit: int = 4,
    persist: bool = True,
) -> dict[str, Any]:
    """Find reusable public images (Openverse) and optionally save top hits to Hub."""
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "query required"}
    limit = max(1, min(int(limit or 4), 8))
    try:
        with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
            resp = client.get(
                "https://api.openverse.org/v1/images/",
                params={"q": q, "page_size": limit, "license": "commercial"},
                headers={"User-Agent": "AI-Hub-Media/1.0"},
            )
        if resp.status_code >= 400:
            return {"ok": False, "error": f"search HTTP {resp.status_code}"}
        payload = resp.json()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}

    results: list[dict[str, Any]] = []
    for item in (payload.get("results") or [])[:limit]:
        url = item.get("url") or item.get("thumbnail")
        if not url:
            continue
        entry: dict[str, Any] = {
            "title": (item.get("title") or "")[:120],
            "url": url,
            "thumbnail": item.get("thumbnail"),
            "license": item.get("license"),
            "creator": item.get("creator"),
            "foreign_landing_url": item.get("foreign_landing_url"),
        }
        if persist:
            got = fetch_image(url)
            if got.get("ok"):
                meta = save_bytes(
                    hub_id=hub_id,
                    user_id=user_id,
                    data=got["bytes"],
                    filename=f"search-{len(results)+1}.{got['ext']}",
                    content_type=got["content_type"],
                    source="media_search",
                    extra_meta={"query": q, "source_url": url, "title": entry["title"]},
                )
                entry["file_id"] = meta["id"]
                entry["size"] = meta["size"]
        results.append(entry)

    return {
        "ok": True,
        "query": q,
        "count": len(results),
        "results": results,
        "hint": (
            "Pick a results[].file_id (or url via media_fetch) and set "
            "slides[].image_file_id / theme.logo_file_id in doc_create."
        ),
    }


MEDIA_FETCH_SPEC = {
    "type": "function",
    "function": {
        "name": "media_fetch",
        "description": (
            "Download an image from a public URL or load a Hub file_id / base64 and "
            "optionally save it to Hub files. Use for logos, photos, slide images. "
            "Pass the returned file_id into doc_create theme/slides."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "file_id": {"type": "string", "description": "Existing Hub image (e.g. user photo)"},
                "b64": {"type": "string", "description": "Raw or data-URI base64 image"},
                "filename": {"type": "string"},
                "persist": {"type": "boolean", "description": "Save to Hub (default true for url/b64)"},
            },
        },
    },
}

BRAND_EXTRACT_SPEC = {
    "type": "function",
    "function": {
        "name": "brand_extract",
        "description": (
            "From ANY website URL: find logo candidates, guess brand colors, save logos as Hub files. "
            "Call this before building a branded pptx. Not limited to one company — works for the URL the user gave."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Site URL, e.g. https://example.com"},
                "max_logos": {"type": "integer"},
            },
            "required": ["url"],
        },
    },
}

MEDIA_SEARCH_SPEC = {
    "type": "function",
    "function": {
        "name": "media_search",
        "description": (
            "Search public licensed images by text query (e.g. 'team meeting office', "
            "'cybersecurity abstract'). Use when the user asks to find similar/stock imagery "
            "for a deck. Returns file_ids ready for doc_create slides."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer"},
                "persist": {"type": "boolean"},
            },
            "required": ["query"],
        },
    },
}
