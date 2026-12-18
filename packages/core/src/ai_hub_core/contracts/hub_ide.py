"""Hub ↔ IDE compatibility contract — load SoT JSON and evaluate versions."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from ai_hub_core.contracts.compatibility import CompatibilityError


def _repo_roots() -> list[Path]:
    here = Path(__file__).resolve()
    roots: list[Path] = []
    for parent in here.parents:
        if (parent / "VERSION").is_file() or (parent / "docs" / "contracts").is_dir():
            roots.append(parent)
    roots.append(Path.cwd())
    return roots


def contract_path() -> Path | None:
    for root in _repo_roots():
        p = root / "docs" / "contracts" / "HUB_IDE_CONTRACT.json"
        if p.is_file():
            return p
    return None


@lru_cache(maxsize=1)
def load_hub_ide_contract() -> dict[str, Any]:
    path = contract_path()
    if path is None:
        raise FileNotFoundError("HUB_IDE_CONTRACT.json not found under docs/contracts/")
    return json.loads(path.read_text(encoding="utf-8"))


def _semver_tuple(version: str) -> tuple[int, int, int]:
    """Parse leading X.Y.Z from SemVer (+ optional channel suffix)."""
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)", (version or "").strip())
    if not m:
        raise CompatibilityError(f"invalid product version: {version!r}")
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def product_in_supported_range(
    version: str,
    *,
    min_v: str | None = None,
    max_v: str | None = None,
) -> bool:
    contract = load_hub_ide_contract()
    rng = contract["hub"]["supportedProductRange"]
    lo = _semver_tuple(min_v or rng["min"])
    hi = _semver_tuple(max_v or rng["max"])
    cur = _semver_tuple(version)
    return lo <= cur <= hi


def evaluate_client_product(version: str | None) -> dict[str, Any]:
    """Return ok/message for an IDE-reported Hub product version."""
    if not version:
        return {"ok": True, "status": "unknown", "message": "product version not reported"}
    try:
        if product_in_supported_range(version):
            return {"ok": True, "status": "supported", "message": None}
    except CompatibilityError as exc:
        return {"ok": False, "status": "invalid", "message": str(exc)}
    return {
        "ok": False,
        "status": "incompatible",
        "message": f"product {version} outside supported Hub range in HUB_IDE_CONTRACT",
    }


def matrix_pairs() -> list[dict[str, Any]]:
    return list(load_hub_ide_contract().get("matrix", {}).get("pairs", []))


def capabilities_contract_block(*, product_version: str) -> dict[str, Any]:
    """Payload fragment for GET /api/v1/product/capabilities."""
    c = load_hub_ide_contract()
    hub = c["hub"]
    ide = c["ide"]
    return {
        "schema_version": c.get("schemaVersion", 1),
        "api_major": hub["apiMajor"],
        "api_prefix": hub["apiPrefix"],
        "product_version": product_version,
        "product_in_range": product_in_supported_range(product_version),
        "supported_product_range": hub["supportedProductRange"],
        "expand_contract": hub.get("expandContractPolicy", {}),
        "ide": {
            "extension_id": ide["extensionId"],
            "extension_version": ide["extensionVersion"],
            "previous_supported_extension": ide.get("previousSupportedExtension"),
            "min_host_vscode": ide["minHostVscode"],
            "recommended_host": ide.get("recommendedHost", {}),
            "auth": ide.get("auth", {}),
        },
        "matrix": matrix_pairs(),
        "diagnostics": c.get("diagnostics", {}),
        "capabilities_ui": c.get("capabilitiesUi", {}),
        "e2e_scenarios": c.get("e2eScenarios", []),
    }


def feature_action_allowed(status: str | None) -> bool:
    """UI may offer an action only for these capability statuses."""
    return (status or "").strip().lower() in {
        "ready",
        "beta",
        "degraded",
        "experimental",
    }
