"""Ops incidents + telemetry events + RLS.

Revision ID: 0005
Revises: 0004
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = ("ops_incidents", "ops_telemetry_events")


def upgrade() -> None:
    from sqlalchemy import inspect

    bind = op.get_bind()
    existing = set(inspect(bind).get_table_names())
    # 0001 create_all(current models) may already have created these tables.
    if "ops_incidents" not in existing:
        op.create_table(
            "ops_incidents",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column("hub_id", sa.String(64), nullable=False, index=True),
            sa.Column("service", sa.String(128), nullable=False, index=True),
            sa.Column("environment", sa.String(64), nullable=False, index=True),
            sa.Column("status", sa.String(32), nullable=False, server_default="received"),
            sa.Column("severity", sa.String(32), nullable=False, server_default="info"),
            sa.Column("title", sa.String(400), nullable=False, server_default=""),
            sa.Column("correlation_key", sa.String(64), nullable=False, index=True),
            sa.Column("open_slot", sa.String(64), nullable=False, server_default=""),
            sa.Column("timeline", sa.JSON(), nullable=False),
            sa.Column("evidence", sa.JSON(), nullable=False),
            sa.Column("hypotheses", sa.JSON(), nullable=False),
            sa.Column("allowed_action_level", sa.String(8), nullable=False, server_default="L0"),
            sa.Column("runbook_id", sa.String(128), nullable=True),
            sa.Column("runbook_attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("verification", sa.JSON(), nullable=False),
            sa.Column("audit", sa.JSON(), nullable=False),
            sa.Column("task_id", sa.Uuid(as_uuid=True), nullable=True),
            sa.Column("kill_switch", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("meta", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint("hub_id", "correlation_key", "open_slot", name="uq_ops_incident_open"),
        )
    if "ops_telemetry_events" not in existing:
        op.create_table(
            "ops_telemetry_events",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column("hub_id", sa.String(64), nullable=False, index=True),
            sa.Column("source", sa.String(64), nullable=False, index=True),
            sa.Column("delivery_id", sa.String(200), nullable=False, server_default=""),
            sa.Column("delivery_fingerprint", sa.String(64), nullable=False, index=True),
            sa.Column("event_type", sa.String(128), nullable=False, server_default=""),
            sa.Column("service", sa.String(128), nullable=False, server_default=""),
            sa.Column("environment", sa.String(64), nullable=False, server_default=""),
            sa.Column("incident_id", sa.Uuid(as_uuid=True), nullable=True),
            sa.Column("payload_meta", sa.JSON(), nullable=False),
            sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint("hub_id", "delivery_fingerprint", name="uq_ops_telemetry_delivery"),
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
    op.drop_table("ops_telemetry_events")
    op.drop_table("ops_incidents")
