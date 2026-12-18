"""MCP discovery health fields (additive; cache also lives in config JSON).

Revision ID: 0003
Revises: 0002
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name != "postgresql":
        # SQLite / tests: columns optional — discovery cached in config JSON
        return
    # 0001 uses create_all(current models), so these columns may already exist.
    from sqlalchemy import inspect

    insp = inspect(conn)
    mcp_cols = {c["name"] for c in insp.get_columns("mcp_servers")} if "mcp_servers" in insp.get_table_names() else set()
    grant_cols = {c["name"] for c in insp.get_columns("mcp_grants")} if "mcp_grants" in insp.get_table_names() else set()
    if "status" not in mcp_cols:
        op.add_column(
            "mcp_servers",
            sa.Column("status", sa.String(32), server_default="unknown", nullable=False),
        )
    if "protocol_version" not in mcp_cols:
        op.add_column("mcp_servers", sa.Column("protocol_version", sa.String(64), nullable=True))
    if "project_id" not in grant_cols:
        op.add_column("mcp_grants", sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name != "postgresql":
        return
    from sqlalchemy import inspect

    insp = inspect(conn)
    mcp_cols = {c["name"] for c in insp.get_columns("mcp_servers")} if "mcp_servers" in insp.get_table_names() else set()
    grant_cols = {c["name"] for c in insp.get_columns("mcp_grants")} if "mcp_grants" in insp.get_table_names() else set()
    if "project_id" in grant_cols:
        op.drop_column("mcp_grants", "project_id")
    if "protocol_version" in mcp_cols:
        op.drop_column("mcp_servers", "protocol_version")
    if "status" in mcp_cols:
        op.drop_column("mcp_servers", "status")
