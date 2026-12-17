from __future__ import annotations

import fnmatch
import re
from pathlib import Path

DEFAULT_DENY_GLOBS = (
    ".env",
    ".env.*",
    "**/secrets/**",
    "**/*.pem",
    "**/*.key",
    "**/id_rsa*",
    "**/credentials.json",
    "**/*secret*",
)

SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?([^\s'\"]+)"),
    re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----[\s\S]+?-----END [A-Z ]+PRIVATE KEY-----"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
]


def is_path_allowed(path: str | Path, allow_roots: list[str], deny_globs: tuple[str, ...] = DEFAULT_DENY_GLOBS) -> bool:
    p = Path(path).resolve()
    roots = [Path(r).resolve() for r in allow_roots]
    if not any(_is_relative_to(p, r) for r in roots):
        return False
    posix = p.as_posix()
    name = p.name
    for pattern in deny_globs:
        if fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch(posix, pattern):
            return False
        # also match relative segments
        for part in p.parts:
            if fnmatch.fnmatch(part, pattern.strip("*/")):
                if "secret" in pattern.lower() or pattern.endswith(".pem"):
                    return False
    # explicit .env block
    if name.startswith(".env"):
        return False
    if p.suffix.lower() in {".pem", ".key"}:
        return False
    return True


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        # Windows drive-letter / separator case differences
        import os

        sp = os.path.normcase(os.path.normpath(str(path)))
        sr = os.path.normcase(os.path.normpath(str(root)))
        sep = os.sep
        return sp == sr or sp.startswith(sr.rstrip(sep) + sep)


def redact_secrets(text: str) -> str:
    out = text
    for pattern in SECRET_PATTERNS:
        out = pattern.sub("[REDACTED]", out)
    return out


def preview_context(snippets: list[dict], max_chars: int = 4000) -> dict:
    """Return auditable preview of what would be sent to Hub/LLM."""
    total = 0
    kept = []
    for s in snippets:
        content = redact_secrets(s.get("content", ""))
        path = s.get("path", "")
        chunk = {"path": path, "chars": len(content), "preview": content[:200]}
        total += len(content)
        kept.append(chunk)
        if total >= max_chars:
            break
    return {"snippets": kept, "total_chars": total, "truncated": total >= max_chars}
