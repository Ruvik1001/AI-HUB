"""Fail-closed hub RLS + non-superuser app role.

Revision ID: 0008
Revises: 0007

Prior policies (0002/0004/0005) allowed access when ``app.hub_id`` was NULL —
that fail-*open* path is removed. FORCE ROW LEVEL SECURITY remains.

Also creates ``aihub_app`` (NOSUPERUSER, NOBYPASSRLS). API/worker must connect
as this role; the bootstrap ``aihub`` superuser bypasses RLS and is for DDL only.

Expand/contract: policy REPLACE only; role CREATE IF NOT EXISTS; GRANTs additive.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0008"
down_revision: str | None = "0007"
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

    op.execute(
        text(
            """
            DO $$
            BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aihub_app') THEN
                CREATE ROLE aihub_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
                  INHERIT LOGIN;
              ELSE
                ALTER ROLE aihub_app NOSUPERUSER NOBYPASSRLS;
              END IF;
            END
            $$;
            """
        )
    )
    op.execute(
        text(
            """
            DO $$
            DECLARE db text := current_database();
            BEGIN
              EXECUTE format('GRANT CONNECT ON DATABASE %I TO aihub_app', db);
              EXECUTE 'GRANT USAGE ON SCHEMA public TO aihub_app';
            END
            $$;
            """
        )
    )

    for table in _TABLES:
        exists = bind.execute(
            text("SELECT to_regclass(:t)"),
            {"t": f"public.{table}"},
        ).scalar()
        if not exists:
            continue
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'DROP POLICY IF EXISTS hub_isolation ON "{table}"')
        op.execute(_FAIL_CLOSED.format(table=table))
        op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "{table}" TO aihub_app')

    op.execute(text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO aihub_app"))
    op.execute(
        text(
            """
            ALTER DEFAULT PRIVILEGES IN SCHEMA public
              GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO aihub_app
            """
        )
    )


def downgrade() -> None:
    """Restore fail-open policy (NOT recommended). Does not drop aihub_app."""
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    open_policy = """
            CREATE POLICY hub_isolation ON "{table}"
            USING (
              hub_id = NULLIF(current_setting('app.hub_id', true), '')
              OR NULLIF(current_setting('app.hub_id', true), '') IS NULL
            )
            WITH CHECK (
              hub_id = NULLIF(current_setting('app.hub_id', true), '')
              OR NULLIF(current_setting('app.hub_id', true), '') IS NULL
            )
            """
    for table in _TABLES:
        exists = bind.execute(
            text("SELECT to_regclass(:t)"),
            {"t": f"public.{table}"},
        ).scalar()
        if not exists:
            continue
        op.execute(f'DROP POLICY IF EXISTS hub_isolation ON "{table}"')
        op.execute(open_policy.format(table=table))
