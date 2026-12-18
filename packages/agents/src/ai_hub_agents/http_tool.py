"""Arbitrary HTTP for assistants (SSRF-hardened; binary save to Hub files)."""

from __future__ import annotations

import re
import socket
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlparse

import httpx

from ai_hub_agents.files_store import save_bytes

MAX_RESP_BYTES = 8_000_000
DEFAULT_TEXT_CHARS = 16_000
TIMEOUT = 45.0

BLOCKED_HOST_SUFFIXES = (
    ".local",
    ".internal",
    ".localhost",
    ".lan",
)

ALLOWED_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._chunks: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ANN001
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        text = data.strip()
        if text:
            self._chunks.append(text)

    def text(self) -> str:
        return "\n".join(self._chunks)


def _is_blocked_ip(ip: str) -> bool:
    from ai_hub_core.outbound_policy import is_blocked_ip

    return is_blocked_ip(ip)


def host_allowed(host: str, *, allow_private: bool = False) -> tuple[bool, str]:
    """Assistant http_request host check — shared IP classification with MCP policy.

    Note: ``allow_private`` remains for Operator Mode only (not a global MCP bypass).
    MCP private access must use per-server egress_allowlist.
    """
    from ai_hub_core.outbound_policy import BLOCKED_HOST_SUFFIXES as _CORE_SUFFIXES
    from ai_hub_core.outbound_policy import is_blocked_ip, parse_host_as_ip

    host = (host or "").strip().lower().rstrip(".")
    if not host:
        return False, "empty host"
    suffixes = tuple(set(BLOCKED_HOST_SUFFIXES) | set(_CORE_SUFFIXES))
    if host == "localhost" or any(host.endswith(s) for s in suffixes):
        if allow_private:
            return True, ""
        return False, f"blocked host: {host}"
    lit = None
    try:
        lit = parse_host_as_ip(host)
    except Exception:  # noqa: BLE001 — OutboundPolicyError on octal forms
        return False, "blocked IP form"
    if lit is not None:
        if is_blocked_ip(lit) and not allow_private:
            return False, f"blocked IP: {host}"
        return True, ""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        return False, f"DNS failed: {exc}"
    for info in infos:
        ip = info[4][0]
        if is_blocked_ip(ip) and not allow_private:
            return False, f"host resolves to blocked IP {ip}"
    return True, ""


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # noqa: BLE001
        return re.sub(r"<[^>]+>", " ", html)
    return parser.text()


def _sanitize_headers(headers: dict | None) -> dict[str, str]:
    out: dict[str, str] = {
        "User-Agent": "AI-Hub-Factory/0.1 (+http_request)",
        "Accept": "*/*",
    }
    if not headers:
        return out
    for k, v in headers.items():
        key = str(k).strip()
        if not key:
            continue
        low = key.lower()
        # Prevent hop-by-hop / smuggling confusion
        if low in {"content-length", "host", "transfer-encoding", "connection"}:
            continue
        out[key] = str(v)[:8000]
    return out


def http_request(
    *,
    url: str,
    method: str = "GET",
    headers: dict | None = None,
    body: str | None = None,
    json_body: Any = None,
    max_chars: int = DEFAULT_TEXT_CHARS,
    save_as: str | None = None,
    hub_id: str | None = None,
    user_id: str | None = None,
    allow_private: bool = False,
) -> dict:
    url = (url or "").strip()
    method = (method or "GET").upper().strip()
    if not url:
        return {"ok": False, "error": "url required"}
    if method not in ALLOWED_METHODS:
        return {"ok": False, "error": f"method not allowed: {method}"}

    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return {"ok": False, "url": url, "error": "Only http/https allowed"}
    ok, reason = host_allowed(parsed.hostname or "", allow_private=allow_private)
    if not ok:
        return {"ok": False, "url": url, "error": reason}

    try:
        max_chars = max(500, min(int(max_chars), 60_000))
    except (TypeError, ValueError):
        max_chars = DEFAULT_TEXT_CHARS

    req_headers = _sanitize_headers(headers)
    kwargs: dict[str, Any] = {"headers": req_headers}
    if json_body is not None:
        kwargs["json"] = json_body
    elif body is not None:
        kwargs["content"] = body.encode("utf-8") if isinstance(body, str) else body

    try:
        with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
            resp = client.request(method, url, **kwargs)
            final = str(resp.url)
            final_host = urlparse(final).hostname or ""
            ok2, reason2 = host_allowed(final_host, allow_private=allow_private)
            if not ok2:
                return {"ok": False, "url": url, "final_url": final, "error": reason2}

            raw = resp.content[:MAX_RESP_BYTES]
            ctype = (resp.headers.get("content-type") or "application/octet-stream").lower()
            is_text = any(
                x in ctype
                for x in (
                    "text/",
                    "json",
                    "xml",
                    "javascript",
                    "csv",
                    "yaml",
                    "markdown",
                    "x-www-form-urlencoded",
                )
            ) or raw[:1] in (b"{", b"[", b"<")

            result: dict[str, Any] = {
                "ok": resp.status_code < 400,
                "url": url,
                "final_url": final,
                "status": resp.status_code,
                "content_type": ctype.split(";")[0].strip(),
                "bytes": len(raw),
                "headers": {
                    k: v
                    for k, v in list(resp.headers.items())[:40]
                    if k.lower() not in {"set-cookie", "authorization"}
                },
                "error": None if resp.status_code < 400 else f"HTTP {resp.status_code}",
            }

            want_save = bool(save_as) or (not is_text and len(raw) > 0)
            if want_save and hub_id and user_id and raw:
                fname = save_as or urlparse(final).path.split("/")[-1] or "download.bin"
                meta = save_bytes(
                    hub_id=hub_id,
                    user_id=user_id,
                    data=raw,
                    filename=fname,
                    content_type=result["content_type"],
                    source="http_download",
                )
                result["file_id"] = meta["id"]
                result["filename"] = meta["filename"]
                result["saved"] = True
                result["attach_to_reply"] = True

            if is_text:
                text = raw.decode("utf-8", errors="replace")
                if "html" in ctype or text.lstrip().lower().startswith(("<!doctype", "<html")):
                    text = html_to_text(text)
                truncated = len(text) > max_chars
                if truncated:
                    text = text[:max_chars] + "\n…[truncated]"
                result["text"] = text
                result["truncated"] = truncated
            elif not result.get("saved"):
                result["text"] = f"(binary {len(raw)} bytes, content-type={ctype})"
            else:
                result["text"] = (
                    f"Saved binary as file_id={result['file_id']} "
                    f"({result.get('filename')}, {len(raw)} bytes)"
                )
            return result
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "url": url, "error": str(exc)}


HTTP_REQUEST_SPEC = {
    "type": "function",
    "function": {
        "name": "http_request",
        "description": (
            "HTTP request with arbitrary method, headers, and body. "
            "Use for APIs, form posts, downloads. "
            "Binary responses are saved to Hub files (file_id) and can be sent to the user. "
            "For simple page reading prefer web_fetch. "
            "Private/localhost targets blocked unless Operator Mode."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "method": {
                    "type": "string",
                    "description": "GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS",
                },
                "headers": {
                    "type": "object",
                    "description": "Request headers (Authorization, Content-Type, …)",
                    "additionalProperties": {"type": "string"},
                },
                "body": {
                    "type": "string",
                    "description": "Raw body string (if not using json)",
                },
                "json": {
                    "type": "object",
                    "description": "JSON body object (sets Content-Type)",
                },
                "save_as": {
                    "type": "string",
                    "description": "Filename to save response body into Hub files",
                },
                "max_chars": {"type": "integer"},
            },
            "required": ["url"],
        },
    },
}
