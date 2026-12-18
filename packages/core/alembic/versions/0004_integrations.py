"""Integration connections, webhook events, sync cursors + RLS.

Revision ID: 0004
Revises: 0003
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = ("integration_connections", "webhook_events", "sync_cursors")


def upgrade() -> None:
    from sqlalchemy import inspect

    bind = op.get_bind()
    existing = set(inspect(bind).get_table_names())
    # 0001 create_all(current models) may already have created these tables.
    if "integration_connections" not in existing:
        op.create_table(
            "integration_connections",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column("hub_id", sa.String(64), nullable=False, index=True),
            sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False, index=True),
            sa.Column("provider", sa.String(64), nullable=False, index=True),
            sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
            sa.Column("scopes", sa.JSON(), nullable=False),
            sa.Column("external_account_id", sa.String(200), nullable=False, server_default=""),
            sa.Column("secret_blob", sa.Text(), nullable=False, server_default=""),
            sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=True),
            sa.Column("meta", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint(
                "hub_id",
                "user_id",
                "provider",
                "external_account_id",
                name="uq_integration_conn_account",
            ),
        )
    if "webhook_events" not in existing:
        op.create_table(
            "webhook_events",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column("hub_id", sa.String(64), nullable=False, index=True),
            sa.Column("provider", sa.String(64), nullable=False, index=True),
            sa.Column("connection_id", sa.Uuid(as_uuid=True), nullable=True),
            sa.Column("delivery_id", sa.String(200), nullable=False, server_default=""),
            sa.Column("delivery_fingerprint", sa.String(64), nullable=False, index=True),
            sa.Column("event_type", sa.String(128), nullable=False, server_default=""),
            sa.Column("status", sa.String(32), nullable=False, server_default="received"),
            sa.Column("payload_meta", sa.JSON(), nullable=False),
            sa.Column("task_id", sa.Uuid(as_uuid=True), nullable=True),
            sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint("hub_id", "delivery_fingerprint", name="uq_webhook_delivery"),
        )
    if "sync_cursors" not in existing:
        op.create_table(
            "sync_cursors",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column("hub_id", sa.String(64), nullable=False, index=True),
            sa.Column("connection_id", sa.Uuid(as_uuid=True), nullable=False, index=True),
            sa.Column("resource", sa.String(128), nullable=False),
            sa.Column("cursor", sa.JSON(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint("connection_id", "resource", name="uq_sync_cursor_resource"),
        )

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
    if bind.dialect.name == "postgresql":
        for table in _TABLES:
            op.execute(f'DROP POLICY IF EXISTS hub_isolation ON "{table}"')
            op.execute(f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY')
            op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
    op.drop_table("sync_cursors")
    op.drop_table("webhook_events")
    op.drop_table("integration_connections")
