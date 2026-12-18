"""Static / unit checks for fail-closed RLS (no live Postgres required)."""

from __future__ import annotations

from pathlib import Path

from ai_hub_core.rls import RLS_HUB_TABLES


def test_migration_0008_policy_has_no_null_bypass():
    root = Path(__file__).resolve().parents[1]
    mig = (root / "packages/core/alembic/versions/0008_rls_fail_closed.py").read_text(
        encoding="utf-8"
    )
    # Upgrade path only (downgrade intentionally restores legacy fail-open)
    upgrade = mig.split("def downgrade")[0]
    assert "_FAIL_CLOSED" in upgrade
    assert "IS NOT NULL" in upgrade
    assert "OR NULLIF(current_setting('app.hub_id', true), '') IS NULL" not in upgrade
    assert "aihub_app" in upgrade
    assert "NOBYPASSRLS" in upgrade
    for table in ("users", "projects", "tasks", "mcp_grants", "task_outbox", "ops_incidents"):
        assert table in upgrade


def test_rls_table_list_covers_core_tenants():
    for table in ("users", "conversations", "tasks", "mcp_servers", "mcp_grants"):
        assert table in RLS_HUB_TABLES


def test_migration_0009_keeps_fail_closed_and_revokes_create():
    root = Path(__file__).resolve().parents[1]
    mig = (root / "packages/core/alembic/versions/0009_tenancy_role_hardening.py").read_text(
        encoding="utf-8"
    )
    assert "REVOKE CREATE ON SCHEMA public FROM aihub_app" in mig
    assert "IS NOT NULL" in mig
    assert "NOBYPASSRLS" in mig
    assert "down_revision" in mig and "0008" in mig
