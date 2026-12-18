"""Repo allowlist, prompt-injection scrubbing, high-risk change detection."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any

# Patterns that must not alter Hub policy / exfiltrate secrets from untrusted text
_INJECTION_MARKERS = re.compile(
    r"(?is)("
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions"
    r"|system\s*prompt"
    r"|exfiltrate|exfiltration"
    r"|send\s+(secrets?|tokens?|credentials?)\s+to"
    r"|aihub[_-]?(policy|allowlist|admin)\s*[:=]"
    r"|override\s+security\s+policy"
    r")"
)

_SECRET_LIKE = re.compile(
    r"(?i)(ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|sk-[A-Za-z0-9]{20,}|-----BEGIN (RSA |OPENSSH )?PRIVATE KEY-----)"
)

# Paths that always require human approval before apply/publish
HIGH_RISK_PATH_PREFIXES = (
    ".github/workflows/",
    "deploy/",
    "infra/",
    "terraform/",
    "pulumi/",
)
HIGH_RISK_NAME_FRAGMENTS = (
    "migration",
    "secret",
    "credential",
    "auth",
    "oauth",
    "dockerfile",
    "compose",
)


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    reason: str | None = None
    scrubbed_title: str = ""
    scrubbed_body: str = ""
    injection_detected: bool = False
    high_risk_paths: tuple[str, ...] = ()


def repo_allowlist() -> set[str] | None:
    """Return allowlist set, or None if unset (fail-closed for live; open for fixture)."""
    raw = (os.getenv("AIHUB_GITHUB_REPO_ALLOWLIST") or "").strip()
    if not raw:
        return None
    if raw == "*":
        return {"*"}
    return {p.strip().lower() for p in raw.split(",") if p.strip()}


def repo_allowed(owner: str, repo: str, *, fixture_mode: bool = False) -> tuple[bool, str | None]:
    full = f"{owner}/{repo}".lower()
    allow = repo_allowlist()
    if fixture_mode:
        return True, None
    if allow is None:
        # Live path without explicit allowlist: deny
        return False, "repo_allowlist_required"
    if "*" in allow or full in allow:
        return True, None
    return False, "repo_not_allowlisted"


def scrub_untrusted_text(text: str, *, max_len: int = 8000) -> tuple[str, bool]:
    """Strip injection markers and secret-shaped strings from issue/README/logs."""
    raw = (text or "")[:max_len]
    injection = bool(_INJECTION_MARKERS.search(raw))
    cleaned = _INJECTION_MARKERS.sub("[scrubbed-injection]", raw)
    cleaned = _SECRET_LIKE.sub("[scrubbed-secret]", cleaned)
    return cleaned, injection


def classify_paths(paths: list[str]) -> tuple[str, ...]:
    risky: list[str] = []
    for p in paths:
        norm = p.replace("\\", "/").lstrip("./").lower()
        if any(norm.startswith(pref) for pref in HIGH_RISK_PATH_PREFIXES):
            risky.append(p)
            continue
        base = norm.split("/")[-1]
        if any(frag in base or frag in norm for frag in HIGH_RISK_NAME_FRAGMENTS):
            risky.append(p)
    return tuple(sorted(set(risky)))


def evaluate_issue_policy(
    *,
    owner: str,
    repo: str,
    title: str,
    body: str,
    fixture_mode: bool = False,
) -> PolicyDecision:
    ok, reason = repo_allowed(owner, repo, fixture_mode=fixture_mode)
    scrubbed_title, inj_t = scrub_untrusted_text(title, max_len=500)
    scrubbed_body, inj_b = scrub_untrusted_text(body, max_len=8000)
    injection = inj_t or inj_b
    if not ok:
        return PolicyDecision(
            allowed=False,
            reason=reason,
            scrubbed_title=scrubbed_title,
            scrubbed_body=scrubbed_body,
            injection_detected=injection,
        )
    return PolicyDecision(
        allowed=True,
        scrubbed_title=scrubbed_title,
        scrubbed_body=scrubbed_body,
        injection_detected=injection,
    )


def redact_mapping(data: dict[str, Any] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in (data or {}).items():
        lk = str(k).lower()
        if lk in {"token", "access_token", "authorization", "password", "secret", "api_key"} or lk.endswith(
            "_token"
        ):
            out[k] = "[redacted]"
        elif isinstance(v, dict):
            out[k] = redact_mapping(v)
        elif isinstance(v, str):
            out[k], _ = scrub_untrusted_text(v, max_len=4000)
        else:
            out[k] = v
    return out
