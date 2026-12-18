"""MCP grant expiry / soft-revoke (expand).

Revision ID: 0006
Revises: 0005

Expand/contract:
  - Expand: add nullable expires_at, revoked_at, created_at (safe).
  - Backfill: NULL role+user_id grants are NOT widened. Optional ops note:
    set role='owner' on legacy anonymous grants if operators want to narrow
    (default leave as-is for matching until rewritten via API).
  - Contract (later): DROP columns only after all readers use model fields.
  - Rollback: downgrade drops columns; active soft-revokes become hard-visible
    again — operators should DELETE revoked rows before downgrade if needed.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name != "postgresql":
        return
    from sqlalchemy import inspect

    insp = inspect(conn)
    if "mcp_grants" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("mcp_grants")}
    if "expires_at" not in cols:
        op.add_column("mcp_grants", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    if "revoked_at" not in cols:
        op.add_column("mcp_grants", sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))
    if "created_at" not in cols:
        op.add_column(
            "mcp_grants",
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        )


def downgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name != "postgresql":
        return
    from sqlalchemy import inspect

    insp = inspect(conn)
    if "mcp_grants" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("mcp_grants")}
    if "created_at" in cols:
        op.drop_column("mcp_grants", "created_at")
    if "revoked_at" in cols:
        op.drop_column("mcp_grants", "revoked_at")
    if "expires_at" in cols:
        op.drop_column("mcp_grants", "expires_at")
