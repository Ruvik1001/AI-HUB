"""Credentials broker — issue secrets only to a named trusted connector.

Does **not** inject all server/hub secrets into the process environment.
Callers pass ``config.sandbox.credentials`` as named refs; unresolved refs fail closed.
"""

from __future__ import annotations

import os
from typing import Any, Mapping

from ai_hub_mcp_manager.errors import McpRuntimeError


def resolve_connector_credentials(config: Mapping[str, Any] | None) -> dict[str, str]:
    """Resolve per-connector credential refs into env key/value pairs.

    Supported shapes under ``config.sandbox.credentials``::

        {
          "env": {
            "MCP_TOKEN": {"env_ref": "MCP_FILESYSTEM_TOKEN"},  # host env key → sandboxed key
          }
        }

    Only listed refs are issued. Bare secret values in ``config.env`` are scrubbed
    elsewhere and must not be used for production connectors.
    """
    cfg = dict(config or {})
    sb = cfg.get("sandbox") if isinstance(cfg.get("sandbox"), dict) else {}
    creds = sb.get("credentials") if isinstance(sb, dict) else None
    if not creds:
        return {}
    if not isinstance(creds, dict):
        raise McpRuntimeError("invalid_credentials_config", "sandbox.credentials must be an object")

    out: dict[str, str] = {}
    env_map = creds.get("env") if isinstance(creds.get("env"), dict) else {}
    for dest_key, spec in env_map.items():
        key = str(dest_key)
        if isinstance(spec, str):
            # Explicit non-secret literal only when marked
            raise McpRuntimeError(
                "credential_ref_required",
                f"credential {key!r} must use env_ref / secret_ref object, not a bare string",
            )
        if not isinstance(spec, dict):
            raise McpRuntimeError("invalid_credential_ref", f"bad credential spec for {key!r}")
        if "env_ref" in spec:
            src = str(spec["env_ref"])
            val = os.environ.get(src)
            if val is None or val == "":
                raise McpRuntimeError(
                    "credential_unavailable",
                    f"credential env_ref {src!r} not set",
                    details={"dest": key},
                )
            out[key] = val
            continue
        if "secret_ref" in spec:
            # Placeholder for vault/SM adapters — fail closed until wired
            raise McpRuntimeError(
                "secret_ref_unsupported",
                "secret_ref adapters not configured; use env_ref for this deployment",
                details={"ref": str(spec.get("secret_ref"))[:120]},
            )
        raise McpRuntimeError("invalid_credential_ref", f"unsupported credential spec for {key!r}")
    return out
