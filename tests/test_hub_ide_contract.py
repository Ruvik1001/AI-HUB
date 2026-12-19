"""Hub ↔ IDE contract SoT + expand/contract helpers."""

from __future__ import annotations

import json
from pathlib import Path

from ai_hub_core.contracts.hub_ide import (
    capabilities_contract_block,
    evaluate_client_product,
    feature_action_allowed,
    load_hub_ide_contract,
    matrix_pairs,
    product_in_supported_range,
)
from ai_hub_core.version import product_version

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "docs" / "contracts" / "HUB_IDE_CONTRACT.json"
SIBLING_IDE = ROOT.parent / "AI-HUB-IDE" / "docs" / "contracts" / "HUB_IDE_CONTRACT.json"


def test_contract_file_loads():
    c = load_hub_ide_contract()
    assert c["schemaVersion"] == 1
    assert c["hub"]["apiMajor"] == "v1"
    assert c["ide"]["extensionVersion"] == "0.6.0"
    assert c["ide"]["recommendedHost"]["upstreamTag"] == "1.151.0"
    assert c["ide"]["productVersion"] == "0.2.3-preview"
    assert c["versions"]["backend"] == "0.3.2-pilot"
    assert c["versions"]["ide"] == "0.2.3-preview"
    assert c["versions"]["localRuntime"] == "0.1.0"
    assert c["versions"]["deploymentBundleSchema"] == "1"
    assert c["versions"]["alembicHead"] == "0011_user_providers"
    assert c["versions"]["codeOssPin"] != c["versions"]["ide"]


def test_product_version_in_supported_range():
    v = product_version()
    assert product_in_supported_range(v)
    assert evaluate_client_product(v)["ok"] is True
    assert evaluate_client_product("1.0.0")["ok"] is False
    assert evaluate_client_product("0.1.0")["ok"] is False


def test_matrix_pairs_cover_required_axes():
    ids = {p["id"] for p in matrix_pairs()}
    assert "current-current" in ids
    assert "current-hub-previous-ide" in ids
    assert "new-ide-oldest-hub" in ids


def test_capabilities_contract_block_shape():
    block = capabilities_contract_block(product_version=product_version())
    assert block["api_prefix"] == "/api/v1"
    assert block["product_in_range"] is True
    assert "additiveFields" in block["expand_contract"]
    assert block["ide"]["auth"]["client"]


def test_feature_action_gate():
    assert feature_action_allowed("ready")
    assert feature_action_allowed("beta")
    assert feature_action_allowed("degraded")
    assert not feature_action_allowed("config_required")
    assert not feature_action_allowed("unsupported")
    assert not feature_action_allowed("disabled")


def test_sibling_ide_contract_matches_when_present():
    """When AI-HUB-IDE sits next to AI-HUB, SoT copies must be identical."""
    if not SIBLING_IDE.is_file():
        return
    a = json.loads(CONTRACT.read_text(encoding="utf-8"))
    b = json.loads(SIBLING_IDE.read_text(encoding="utf-8"))
    # Ignore mirror comment difference only
    a.pop("$schema_comment", None)
    b.pop("$schema_comment", None)
    assert a == b
