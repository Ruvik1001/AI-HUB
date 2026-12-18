"""Immutable image/package pinning for production MCP STDIO sandboxes."""

from __future__ import annotations

import re
from typing import Any

from ai_hub_mcp_manager.errors import McpRuntimeError

_DIGEST_RE = re.compile(r"@sha256:[a-fA-F0-9]{64}$")
_SHA_RE = re.compile(r"^[a-fA-F0-9]{64}$")


def require_pinned_image(config: dict[str, Any]) -> str:
    """Return ``image@sha256:…`` or raise. Production must not use floating tags alone."""
    sb = config.get("sandbox") if isinstance(config.get("sandbox"), dict) else {}
    image = (sb.get("image") or config.get("image") or "").strip()
    digest = (sb.get("image_digest") or config.get("image_digest") or "").strip()

    if not image:
        raise McpRuntimeError(
            "sandbox_image_required",
            "production STDIO requires sandbox.image pinned by digest",
            details={"hint": "set sandbox.image to name@sha256:<64 hex>"},
        )

    if _DIGEST_RE.search(image):
        return image

    if digest:
        d = digest.removeprefix("sha256:")
        if not _SHA_RE.match(d):
            raise McpRuntimeError("sandbox_image_digest_invalid", "image_digest must be 64 hex chars")
        # Strip any existing tag before appending digest
        base = image.split("@", 1)[0]
        return f"{base}@sha256:{d.lower()}"

    raise McpRuntimeError(
        "sandbox_image_unpinned",
        "floating tags are not allowed; pin image with @sha256:… or image_digest",
        details={"image": image[:200]},
    )


def package_pin_metadata(config: dict[str, Any]) -> dict[str, str]:
    """Optional package pins recorded in audit metadata (uv/npm versions)."""
    sb = config.get("sandbox") if isinstance(config.get("sandbox"), dict) else {}
    pins = sb.get("package_pins") if isinstance(sb, dict) else None
    if not isinstance(pins, dict):
        return {}
    return {str(k): str(v) for k, v in pins.items()}
