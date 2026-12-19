"""Per-user providers and computer-use grants.

Revision ID: 0011_user_providers
Revises: 0010_job_envelope
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text

revision = "0011_user_providers"
down_revision = "0010_job_envelope"
branch_labels = None
depends_on = None

_NEW_TABLES = ("user_providers", "computer_use_grants")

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
    conn = op.get_bind()
    insp = sa.inspect(conn)
    names = set(insp.get_table_names())

    if "user_providers" not in names:
        op.create_table(
            "user_providers",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("hub_id", sa.String(64), nullable=False, index=True),
            sa.Column("user_id", sa.Uuid(), nullable=False, index=True),
            sa.Column("name", sa.String(120), nullable=False),
            sa.Column("kind", sa.String(64), nullable=False, server_default="openai_compatible"),
            sa.Column("base_url", sa.String(500), nullable=False),
            sa.Column("models", sa.JSON(), nullable=False),
            sa.Column("secret_blob", sa.Text(), nullable=False, server_default=""),
            sa.Column("allow_lan", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint("hub_id", "user_id", "name", name="uq_user_provider_name"),
        )

    if "computer_use_grants" not in names:
        op.create_table(
            "computer_use_grants",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("hub_id", sa.String(64), nullable=False, index=True),
            sa.Column("user_id", sa.Uuid(), nullable=False, index=True),
            sa.Column("device_id", sa.String(128), nullable=False, server_default=""),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("allowlist", sa.JSON(), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        )

    if conn.dialect.name != "postgresql":
        return
    for table in _NEW_TABLES:
        exists = conn.execute(text("SELECT to_regclass(:t)"), {"t": f"public.{table}"}).scalar()
        if not exists:
            continue
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'DROP POLICY IF EXISTS hub_isolation ON "{table}"')
        op.execute(_FAIL_CLOSED.format(table=table))
        op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "{table}" TO aihub_app')


def downgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)
    names = set(insp.get_table_names())
    for table in reversed(_NEW_TABLES):
        if table in names:
            op.drop_table(table)
