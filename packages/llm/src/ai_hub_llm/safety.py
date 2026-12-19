"""SSRF / credential hygiene for LLM provider URLs and logs."""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlparse

_SECRET_RE = re.compile(
    r"(?i)(Bearer\s+)[A-Za-z0-9._\-]+|(sk-[A-Za-z0-9]{8,})|(gho_[A-Za-z0-9]+)|(ghp_[A-Za-z0-9]+)"
)

# Hostnames that must never be used as user-supplied or misconfigured provider bases
_BLOCKED_HOST_SUFFIXES = (
    ".internal",
    ".local",
    ".localhost",
)
_BLOCKED_HOSTS = frozenset(
    {
        "localhost",
        "127.0.0.1",
        "0.0.0.0",
        "::1",
        "metadata.google.internal",
        "169.254.169.254",
        "metadata",
    }
)


def redact_secrets(text: str, *, max_len: int = 2000) -> str:
    s = (text or "")[:max_len]
    return _SECRET_RE.sub(r"\1[redacted]", s)


def key_fingerprint(api_key: str | None) -> str | None:
    raw = (api_key or "").strip()
    if not raw:
        return None
    if len(raw) <= 8:
        return "****"
    return f"…{raw[-4:]}"


def _is_private_ip(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
    )


_METADATA_HOSTS = frozenset(
    {
        "metadata.google.internal",
        "169.254.169.254",
        "metadata",
        "metadata.azure.com",
    }
)


def validate_provider_base_url(
    url: str,
    *,
    allow_http_local: bool = False,
    allow_loopback: bool = False,
    allow_lan: bool = False,
) -> tuple[bool, str | None]:
    """Reject SSRF-prone bases. Env-configured cloud URLs must be https + public DNS/IP.

    User-owned LAN/self-hosted endpoints may set ``allow_lan`` after explicit consent.
    Cloud metadata addresses stay blocked even with LAN consent.
    """
    raw = (url or "").strip()
    if not raw:
        return False, "empty_base_url"
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if not host:
        return False, "missing_host"
    if scheme not in {"http", "https"}:
        return False, "scheme_not_allowed"
    if host in _METADATA_HOSTS:
        return False, "blocked_host"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_link_local or str(ip) == "169.254.169.254":
            return False, "blocked_host"
    except ValueError:
        pass
    loopback_ok = allow_loopback or allow_lan
    lan_ok = allow_lan
    if scheme == "http" and not (allow_http_local or lan_ok or loopback_ok):
        return False, "http_not_allowed"
    if host in _BLOCKED_HOSTS or any(host.endswith(suf) for suf in _BLOCKED_HOST_SUFFIXES):
        if not (loopback_ok and host in {"localhost", "127.0.0.1", "::1"}):
            if not (lan_ok and host.endswith(".local")):
                return False, "blocked_host"
    if _is_private_ip(host) and not (allow_loopback or lan_ok):
        return False, "private_ip_blocked"
    # Block obvious credential-in-URL
    if parsed.username or parsed.password:
        return False, "credentials_in_url"
    return True, None


def hostname_only(url: str) -> str | None:
    try:
        return urlparse(url).hostname
    except Exception:  # noqa: BLE001
        return None
