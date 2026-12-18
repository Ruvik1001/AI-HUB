"""Scrub process environment — never inject host/server secrets by default."""

from __future__ import annotations

import os
import re
from typing import Any, Mapping

# Minimal set passed into sandboxed MCP STDIO processes.
_PASS_THROUGH = frozenset(
    {
        "PATH",
        "HOME",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "TERM",
        "TMPDIR",
        "TMP",
        "TEMP",
        "TZ",
        "USER",
        "LOGNAME",
        "PYTHONIOENCODING",
        "PYTHONUTF8",
        "NODE_OPTIONS",  # only if explicitly allowlisted below — see scrub
    }
)

# Never inherit these from the host even if listed in config.env keys.
_BLOCK_SUBSTRINGS = (
    "SECRET",
    "TOKEN",
    "PASSWORD",
    "PASSWD",
    "CREDENTIAL",
    "AUTHORIZATION",
    "API_KEY",
    "PRIVATE_KEY",
    "JWT",
    "DATABASE_URL",
    "REDIS_URL",
    "AWS_",
    "AZURE_",
    "GOOGLE_APPLICATION",
    "KUBE",
    "DOCKER",
    "SSH_",
    "PGPASSWORD",
)

_BLOCK_EXACT = frozenset(
    {
        "DATABASE_URL",
        "REDIS_URL",
        "JWT_SECRET",
        "LITELLM_API_KEY",
        "ROUTERAI_API_KEY",
        "QCODE_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GITHUB_TOKEN",
        "TELEGRAM_BOT_TOKEN",
        "SEED_OWNER_PASSWORD",
        "POSTGRES_PASSWORD",
        "AIHUB_MCP_STDIO_TRUSTED_HOST",
    }
)

_SAFE_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _blocked_key(key: str) -> bool:
    u = key.upper()
    if u in _BLOCK_EXACT:
        return True
    if u.endswith(("_KEY", "_SECRET", "_TOKEN", "_PASSWORD", "_PASSWD", "_CREDENTIAL")):
        return True
    return any(s in u for s in _BLOCK_SUBSTRINGS)


def scrub_host_env(*, pass_through: frozenset[str] | None = None) -> dict[str, str]:
    """Build a minimal env from the current process (allowlisted keys only)."""
    allow = pass_through or _PASS_THROUGH
    out: dict[str, str] = {}
    for k in allow:
        if k == "NODE_OPTIONS":
            continue  # do not inherit host NODE_OPTIONS (can inject -r)
        v = os.environ.get(k)
        if v is not None and not _blocked_key(k):
            out[k] = v
    # Force safe locale defaults when missing
    out.setdefault("LANG", "C.UTF-8")
    out.setdefault("LC_ALL", "C.UTF-8")
    out.setdefault("PYTHONIOENCODING", "utf-8")
    return out


def scrub_config_env(
    env: Mapping[str, Any] | None,
    *,
    credential_allowlist: frozenset[str] | None = None,
) -> dict[str, str]:
    """Filter explicit ``config.env`` — drop secret-looking keys unless allowlisted via broker."""
    allow = credential_allowlist or frozenset()
    out: dict[str, str] = {}
    for k, v in (env or {}).items():
        key = str(k)
        if not _SAFE_KEY_RE.match(key):
            continue
        if _blocked_key(key) and key not in allow and key.upper() not in {a.upper() for a in allow}:
            continue
        if isinstance(v, dict):
            # secret_ref objects are resolved by credentials broker; skip raw here
            continue
        out[key] = str(v)
    return out


def merge_sandbox_env(
    *,
    config_env: Mapping[str, Any] | None,
    broker_env: Mapping[str, str] | None = None,
    extra: Mapping[str, str] | None = None,
    inherit_host: bool = True,
) -> dict[str, str]:
    """Compose final env for a sandboxed STDIO process."""
    base = scrub_host_env() if inherit_host else {"LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    # Broker wins over scrubbed config; never merge raw host secrets
    allow = frozenset((broker_env or {}).keys())
    base.update(scrub_config_env(config_env, credential_allowlist=allow))
    if broker_env:
        base.update({str(k): str(v) for k, v in broker_env.items()})
    if extra:
        base.update({str(k): str(v) for k, v in extra.items() if not _blocked_key(str(k))})
    return base
