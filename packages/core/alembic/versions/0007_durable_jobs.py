"""Durable jobs expand: lease columns, outbox, inbox.

Revision ID: 0007
Revises: 0006

Expand/contract:
  - Expand: nullable lease/scheduling columns on tasks; new outbox/inbox tables.
  - Backfill: copy checkpoint.idempotency_key / lease_* into columns when present.
  - Contract (later): stop writing lease fields into checkpoint JSON only.
  - Rollback: drops new tables/columns; checkpoint JSON remains source during downgrade window.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name != "postgresql":
        return
    from sqlalchemy import inspect, text

    insp = inspect(conn)
    if "tasks" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("tasks")}
        adds = [
            ("idempotency_key", sa.Column("idempotency_key", sa.String(128), nullable=True)),
            ("lease_owner", sa.Column("lease_owner", sa.String(128), nullable=True)),
            ("lease_until", sa.Column("lease_until", sa.Float(), nullable=True)),
            ("attempts", sa.Column("attempts", sa.Integer(), server_default="0", nullable=False)),
            ("max_attempts", sa.Column("max_attempts", sa.Integer(), server_default="5", nullable=False)),
            ("next_run_at", sa.Column("next_run_at", sa.Float(), nullable=True)),
            ("deadline_at", sa.Column("deadline_at", sa.Float(), nullable=True)),
            ("cancel_requested", sa.Column("cancel_requested", sa.Boolean(), server_default=sa.text("false"), nullable=False)),
            ("cancel_mode", sa.Column("cancel_mode", sa.String(32), nullable=True)),
            ("dead_letter_reason", sa.Column("dead_letter_reason", sa.String(300), nullable=True)),
            ("side_effect_cursor", sa.Column("side_effect_cursor", sa.String(128), nullable=True)),
            ("queued_at", sa.Column("queued_at", sa.Float(), nullable=True)),
        ]
        for name, col in adds:
            if name not in cols:
                op.add_column("tasks", col)
        # Indexes / unique (idempotent-ish)
        idxs = {i["name"] for i in insp.get_indexes("tasks")}
        if "ix_tasks_status" not in idxs and "status" in (cols | {a[0] for a in adds}):
            try:
                op.create_index("ix_tasks_status", "tasks", ["status"])
            except Exception:  # noqa: BLE001
                pass
        if "ix_tasks_lease_until" not in idxs:
            try:
                op.create_index("ix_tasks_lease_until", "tasks", ["lease_until"])
            except Exception:  # noqa: BLE001
                pass
        if "ix_tasks_next_run_at" not in idxs:
            try:
                op.create_index("ix_tasks_next_run_at", "tasks", ["next_run_at"])
            except Exception:  # noqa: BLE001
                pass
        uqs = {u["name"] for u in insp.get_unique_constraints("tasks")}
        if "uq_tasks_hub_idempotency" not in uqs:
            try:
                op.create_unique_constraint(
                    "uq_tasks_hub_idempotency", "tasks", ["hub_id", "idempotency_key"]
                )
            except Exception:  # noqa: BLE001
                pass
        # Best-effort backfill from checkpoint JSON
        try:
            conn.execute(
                text(
                    """
                    UPDATE tasks
                    SET idempotency_key = COALESCE(
                        idempotency_key,
                        checkpoint->>'idempotency_key'
                    )
                    WHERE idempotency_key IS NULL
                      AND checkpoint ? 'idempotency_key'
                    """
                )
            )
        except Exception:  # noqa: BLE001
            pass

    if "task_outbox" not in insp.get_table_names():
        op.create_table(
            "task_outbox",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("hub_id", sa.String(64), nullable=False),
            sa.Column("aggregate_type", sa.String(64), nullable=False),
            sa.Column("aggregate_id", sa.String(64), nullable=False),
            sa.Column("event_type", sa.String(64), nullable=False),
            sa.Column("payload", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
            sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("attempts", sa.Integer(), server_default="0"),
            sa.Column("last_error", sa.String(500), nullable=True),
        )
        op.create_index("ix_task_outbox_hub_id", "task_outbox", ["hub_id"])
        op.create_index("ix_task_outbox_aggregate_id", "task_outbox", ["aggregate_id"])
        op.create_index("ix_task_outbox_event_type", "task_outbox", ["event_type"])

    if "task_inbox" not in insp.get_table_names():
        op.create_table(
            "task_inbox",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("hub_id", sa.String(64), nullable=False),
            sa.Column("idempotency_key", sa.String(200), nullable=False),
            sa.Column("source", sa.String(64), nullable=False),
            sa.Column("payload_hash", sa.String(64), nullable=True),
            sa.Column("result", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
            sa.UniqueConstraint("hub_id", "idempotency_key", name="uq_task_inbox_hub_key"),
        )
        op.create_index("ix_task_inbox_hub_id", "task_inbox", ["hub_id"])


def downgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name != "postgresql":
        return
    from sqlalchemy import inspect

    insp = inspect(conn)
    if "task_inbox" in insp.get_table_names():
        op.drop_table("task_inbox")
    if "task_outbox" in insp.get_table_names():
        op.drop_table("task_outbox")
    if "tasks" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("tasks")}
        for name in (
            "queued_at",
            "side_effect_cursor",
            "dead_letter_reason",
            "cancel_mode",
            "cancel_requested",
            "deadline_at",
            "next_run_at",
            "max_attempts",
            "attempts",
            "lease_until",
            "lease_owner",
            "idempotency_key",
        ):
            if name in cols:
                op.drop_column("tasks", name)
