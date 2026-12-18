"""Expand tasks with unified job envelope columns (project/kind/correlation/fencing).

Revision ID: 0010_job_envelope
Revises: 0009
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0010_job_envelope"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)
    if "tasks" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("tasks")}
    additions = [
        ("project_id", sa.Column("project_id", sa.Uuid(), nullable=True)),
        ("kind", sa.Column("kind", sa.String(64), nullable=True)),
        ("schema_version", sa.Column("schema_version", sa.String(16), server_default="1", nullable=False)),
        ("correlation_id", sa.Column("correlation_id", sa.String(64), nullable=True)),
        ("fencing_token", sa.Column("fencing_token", sa.Integer(), server_default="0", nullable=False)),
    ]
    for name, col in additions:
        if name not in cols:
            op.add_column("tasks", col)
    # Indexes (best-effort)
    existing_idx = {i["name"] for i in insp.get_indexes("tasks")}
    for idx_name, cols_list in (
        ("ix_tasks_project_id", ["project_id"]),
        ("ix_tasks_kind", ["kind"]),
        ("ix_tasks_correlation_id", ["correlation_id"]),
    ):
        if idx_name not in existing_idx:
            try:
                op.create_index(idx_name, "tasks", cols_list)
            except Exception:  # noqa: BLE001
                pass


def downgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)
    if "tasks" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("tasks")}
    for idx in ("ix_tasks_project_id", "ix_tasks_kind", "ix_tasks_correlation_id"):
        try:
            op.drop_index(idx, table_name="tasks")
        except Exception:  # noqa: BLE001
            pass
    for name in ("fencing_token", "correlation_id", "schema_version", "kind", "project_id"):
        if name in cols:
            op.drop_column("tasks", name)
