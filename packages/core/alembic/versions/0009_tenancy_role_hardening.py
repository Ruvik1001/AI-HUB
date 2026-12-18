"""Tenancy role hardening — revoke DDL from aihub_app; re-assert fail-closed RLS.

Revision ID: 0009
Revises: 0008

Expand: additive REVOKE CREATE; re-CREATE fail-closed policies (idempotent DROP+CREATE);
ensure FORCE RLS. Contract: downgrade restores USAGE-only posture notes (cannot safely
re-add fail-open). Does not drop aihub_app.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Keep aligned with ai_hub_core.rls.RLS_HUB_TABLES
_TABLES = [
    "users",
    "audit_logs",
    "conversations",
    "messages",
    "usage_records",
    "memory_items",
    "projects",
    "tasks",
    "task_outbox",
    "task_inbox",
    "mcp_servers",
    "mcp_grants",
    "device_sessions",
    "integration_connections",
    "webhook_events",
    "sync_cursors",
    "ops_incidents",
    "ops_telemetry_events",
]

_FAIL_CLOSED = """
CREATE POLICY hub_isolation ON "{table}"
FOR ALL
USING (
  NULLIF(current_setting('app.hub_id', true), '') IS NOT NULL
  AND hub_id = current_setting('app.hub_id', true)
)
WITH CHECK (
  NULLIF(current_setting('app.hub_id', true), '') IS NOT NULL
  AND hub_id = current_setting('app.hub_id', true)
)
"""


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # Runtime role must not create objects in public (least privilege)
    op.execute(text("REVOKE CREATE ON SCHEMA public FROM aihub_app"))
    op.execute(text("ALTER ROLE aihub_app NOSUPERUSER NOBYPASSRLS"))

    for table in _TABLES:
        exists = bind.execute(
            text("SELECT to_regclass(:t)"),
            {"t": f"public.{table}"},
        ).scalar()
        if not exists:
            continue
        # If somehow owned by app role, reassign to current migration user
        op.execute(
            text(
                f"""
                DO $$
                DECLARE own name;
                BEGIN
                  SELECT pg_get_userbyid(c.relowner) INTO own
                  FROM pg_class c WHERE c.oid = to_regclass('public.{table}');
                  IF own = 'aihub_app' THEN
                    EXECUTE format('ALTER TABLE %I OWNER TO %I', '{table}', current_user);
                  END IF;
                END $$;
                """
            )
        )
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'DROP POLICY IF EXISTS hub_isolation ON "{table}"')
        op.execute(_FAIL_CLOSED.format(table=table))
        op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "{table}" TO aihub_app')

    op.execute(text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO aihub_app"))


def downgrade() -> None:
    """Cannot restore CREATE safely as default; leave fail-closed policies in place."""
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    # Intentional no-op for policies — rolling back to fail-open is forbidden.
    op.execute(text("SELECT 1"))
