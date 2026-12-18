"""Unit tests for tenancy glossary / topology gates (no Postgres required)."""

from __future__ import annotations

import pytest
from ai_hub_core.config import HubMode, Settings
from ai_hub_core.tenancy import (
    SCOPE_GLOSSARY,
    assert_shared_topology_allowed,
    reject_client_tenancy_fields,
    resolve_hub_id_for_request,
)


def test_scope_glossary_covers_required_terms():
    for key in ("installation", "hub", "tenant", "organization", "project", "user"):
        assert key in SCOPE_GLOSSARY


def test_resolve_hub_uses_settings_not_token_alone():
    settings = Settings(hub_id="install-hub", hub_mode=HubMode.DEDICATED)
    assert resolve_hub_id_for_request(settings=settings, token_hub_id="install-hub") == "install-hub"
    with pytest.raises(PermissionError):
        resolve_hub_id_for_request(settings=settings, token_hub_id="other-hub")


def test_shared_mode_rejected_without_override(monkeypatch):
    monkeypatch.delenv("AIHUB_ALLOW_SHARED_MULTI_TENANT", raising=False)
    settings = Settings(hub_id="h1", hub_mode=HubMode.SHARED)
    with pytest.raises(RuntimeError, match="unsupported"):
        assert_shared_topology_allowed(settings)


def test_shared_mode_lab_override(monkeypatch):
    monkeypatch.setenv("AIHUB_ALLOW_SHARED_MULTI_TENANT", "1")
    settings = Settings(hub_id="h1", hub_mode=HubMode.SHARED)
    assert_shared_topology_allowed(settings)
    assert resolve_hub_id_for_request(settings=settings, token_hub_id="h1") == "h1"


def test_reject_client_tenancy_fields():
    reject_client_tenancy_fields({"title": "ok"})
    with pytest.raises(PermissionError, match="hub_id"):
        reject_client_tenancy_fields({"hub_id": "evil"})
    with pytest.raises(PermissionError, match="tenant_id"):
        reject_client_tenancy_fields({"tenant_id": "x"})
