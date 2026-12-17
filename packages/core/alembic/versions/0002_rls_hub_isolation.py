"""Enable RLS hub isolation on tenant tables (PostgreSQL only).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = [
    "users",
    "audit_logs",
    "conversations",
    "messages",
    "usage_records",
    "memory_items",
    "projects",
    "tasks",
    "mcp_servers",
    "mcp_grants",
    "device_sessions",
]


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table in _TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'DROP POLICY IF EXISTS hub_isolation ON "{table}"')
        op.execute(
            f"""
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
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table in _TABLES:
        op.execute(f'DROP POLICY IF EXISTS hub_isolation ON "{table}"')
        op.execute(f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
