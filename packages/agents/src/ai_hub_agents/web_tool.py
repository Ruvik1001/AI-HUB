"""Public HTTP fetch for assistants (read-only, SSRF-hardened)."""

from __future__ import annotations

import ipaddress
import re
import socket
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx

MAX_BYTES = 1_500_000
DEFAULT_CHARS = 14_000
TIMEOUT = 25.0

BLOCKED_HOST_SUFFIXES = (
    ".local",
    ".internal",
    ".localhost",
    ".lan",
)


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
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False  # not an IP literal
    return bool(
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_reserved
        or addr.is_multicast
        or addr.is_unspecified
    )


def _host_allowed(host: str) -> tuple[bool, str]:
    host = (host or "").strip().lower().rstrip(".")
    if not host:
        return False, "empty host"
    if host == "localhost" or host.endswith(BLOCKED_HOST_SUFFIXES):
        return False, f"blocked host: {host}"
    # Literal IP in URL
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if _is_blocked_ip(host):
            return False, f"blocked IP: {host}"
        return True, ""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        return False, f"DNS failed: {exc}"
    for info in infos:
        ip = info[4][0]
        if _is_blocked_ip(ip):
            return False, f"host resolves to blocked IP {ip}"
    return True, ""


def _html_to_text(html: str) -> str:
    parser = _TextExtractor()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # noqa: BLE001
        return re.sub(r"<[^>]+>", " ", html)
    return parser.text()


def _github_readme_candidates(url: str) -> list[str]:
    """If URL is a GitHub profile/repo page, also try raw README locations."""
    parsed = urlparse(url)
    if parsed.netloc.lower() not in {"github.com", "www.github.com"}:
        return []
    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if not parts:
        return []
    user = parts[0]
    if len(parts) == 1:
        # Profile README repo: user/user
        return [
            f"https://raw.githubusercontent.com/{user}/{user}/main/README.md",
            f"https://raw.githubusercontent.com/{user}/{user}/master/README.md",
        ]
    if len(parts) >= 2 and parts[1] not in {"settings", "sponsors", "packages"}:
        repo = parts[1]
        branch_hint = parts[3] if len(parts) >= 4 and parts[2] in {"tree", "blob"} else None
        branches = [branch_hint] if branch_hint else ["main", "master"]
        out: list[str] = []
        for b in branches:
            if not b:
                continue
            out.append(f"https://raw.githubusercontent.com/{user}/{repo}/{b}/README.md")
        return out
    return []


def _fetch_once(url: str, *, max_chars: int) -> dict:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return {"ok": False, "url": url, "error": "Only http/https allowed"}
    ok, reason = _host_allowed(parsed.hostname or "")
    if not ok:
        return {"ok": False, "url": url, "error": reason}

    headers = {
        "User-Agent": "AI-Hub-Factory/0.1 (+web_fetch; read-only)",
        "Accept": "text/*,application/json,application/xhtml+xml,*/*;q=0.8",
    }
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True, headers=headers) as client:
        # Re-check final host after redirects
        resp = client.get(url)
        final = str(resp.url)
        final_host = urlparse(final).hostname or ""
        ok2, reason2 = _host_allowed(final_host)
        if not ok2:
            return {"ok": False, "url": url, "final_url": final, "error": reason2}
        raw = resp.content[:MAX_BYTES]
        ctype = (resp.headers.get("content-type") or "").lower()
        text = raw.decode("utf-8", errors="replace")
        if "html" in ctype or text.lstrip().lower().startswith("<!doctype") or text.lstrip().lower().startswith(
            "<html"
        ):
            text = _html_to_text(text)
        text = text.strip()
        truncated = len(text) > max_chars
        if truncated:
            text = text[:max_chars] + "\n…[truncated]"
        return {
            "ok": resp.status_code < 400,
            "url": url,
            "final_url": final,
            "status": resp.status_code,
            "content_type": ctype.split(";")[0].strip(),
            "chars": len(text),
            "truncated": truncated,
            "text": text,
            "error": None if resp.status_code < 400 else f"HTTP {resp.status_code}",
        }


def web_fetch(url: str, max_chars: int = DEFAULT_CHARS) -> dict:
    """Fetch a public URL and return plain text (HTML stripped)."""
    url = (url or "").strip()
    if not url:
        return {"ok": False, "url": url, "error": "url required"}
    try:
        max_chars = int(max_chars)
    except (TypeError, ValueError):
        max_chars = DEFAULT_CHARS
    max_chars = max(500, min(max_chars, 40_000))

    extras: list[dict] = []
    # Prefer raw README for GitHub profile/repo pages (HTML is mostly chrome)
    for alt in _github_readme_candidates(url):
        alt_res = _fetch_once(alt, max_chars=max_chars)
        extras.append({"url": alt, "ok": alt_res.get("ok"), "status": alt_res.get("status")})
        if alt_res.get("ok") and (alt_res.get("text") or "").strip():
            alt_res["resolved_from"] = url
            alt_res["attempts"] = extras
            return alt_res

    primary = _fetch_once(url, max_chars=max_chars)
    primary["attempts"] = extras
    return primary


WEB_FETCH_SPEC = {
    "type": "function",
    "function": {
        "name": "web_fetch",
        "description": (
            "Fetch a public http(s) URL and return readable text. "
            "Use for GitHub README/profile pages, docs, news — never invent page contents. "
            "For GitHub user profile, pass https://github.com/USERNAME "
            "(tool also tries raw profile README). "
            "Blocked: localhost, private IPs, non-http schemes."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Full URL, e.g. https://github.com/Ruvik1001",
                },
                "max_chars": {
                    "type": "integer",
                    "description": "Max characters of body to return (default 14000)",
                },
            },
            "required": ["url"],
        },
    },
}
