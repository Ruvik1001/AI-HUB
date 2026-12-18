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
    op.add_column("mcp_servers", sa.Column("status", sa.String(32), server_default="unknown", nullable=False))
    op.add_column("mcp_servers", sa.Column("protocol_version", sa.String(64), nullable=True))
    op.add_column("mcp_grants", sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name != "postgresql":
        return
    op.drop_column("mcp_grants", "project_id")
    op.drop_column("mcp_servers", "protocol_version")
    op.drop_column("mcp_servers", "status")
