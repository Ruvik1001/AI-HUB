"""Regression: cloud Hub + IDE remain usable without Local Runtime / models."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from ai_hub_core.config import Settings
from ai_hub_llm.providers import PROVIDER_CATALOG, executor_for_provider
from ai_hub_llm.router import ModelRouter
from ai_hub_local_runtime.config import RuntimeConfig

pytestmark = [pytest.mark.regression, pytest.mark.unit]


@pytest.mark.asyncio
async def test_cloud_router_works_with_llm_mock_without_local_runtime():
    r = ModelRouter(Settings(llm_mock=True), mock=True)
    out = await r.chat(messages=[{"role": "user", "content": "regression-cloud"}])
    assert out.content
    assert out.mocked is True


def test_cloud_providers_still_catalogued():
    ids = {p.id for p in PROVIDER_CATALOG}
    assert "routerai" in ids or "qcode" in ids or "litellm" in ids
    assert executor_for_provider("routerai") == "cloud" or "routerai" not in ids


def test_ide_extension_does_not_bundle_model_weights():
    """IDE install must not require shipping GGUF/safetensors in the extension package."""
    roots = [
        Path(__file__).resolve().parents[2] / "AI-HUB-IDE" / "extensions" / "ai-hub",
        Path(__file__).resolve().parents[1] / "apps" / "vscode-extension",
    ]
    found = False
    for root in roots:
        if not root.is_dir():
            continue
        found = True
        weights = list(root.rglob("*.gguf")) + list(root.rglob("*.safetensors"))
        assert weights == [], f"extension must not ship model weights: {weights[:3]}"
        pkg = root / "package.json"
        if pkg.is_file():
            data = json.loads(pkg.read_text(encoding="utf-8"))
            # Local AI Manager is optional command — not a required install step for models
            cmds = [c.get("command") for c in (data.get("contributes") or {}).get("commands") or []]
            # Presence of localAiManager is fine; absence of mandatory model install is the guard
            assert "aihub.localAiManager" in cmds or root.name == "vscode-extension"
    if not found:
        pytest.skip("IDE extension tree not present in this checkout")


def test_runtime_optional_ide_survives_offline_loopback_config():
    """Misconfigured/non-running Runtime must not be required to construct Hub settings."""
    s = Settings(llm_mock=True)
    assert s.llm_mock is True
    cfg = RuntimeConfig(host="127.0.0.1", port=8741)
    cfg.validate_bind()
    # No serve() called — proving Hub path independent of Runtime process


def test_hardening_tools_forbidden_regression():
    """Stage 10 defect guard: tools on Runtime chat stay forbidden."""
    from ai_hub_local_runtime.hardening.privilege import (
        PrivilegeError,
        assert_no_runtime_tool_execution,
    )

    with pytest.raises(PrivilegeError):
        assert_no_runtime_tool_execution(tools=[{"type": "function"}])


def test_metrics_record_error_no_deadlock_regression():
    """Stage 10 defect: nested lock in record_error hung request path."""
    from ai_hub_local_runtime.hardening.metrics import reset_metrics_for_tests

    m = reset_metrics_for_tests()
    m.record_error("tools_forbidden_on_local_runtime")
    m.incr("privilege_denied")
    assert m.snapshot()["counters"]["errors_total"] >= 1
