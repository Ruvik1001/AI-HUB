"""Initial schema from SQLAlchemy models (idempotent for create_all DBs).

Revision ID: 0001
Revises:
Create Date: 2026-03-16
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import inspect

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Import models so metadata is complete.
    from ai_hub_core import models  # noqa: F401
    from ai_hub_core.db import Base

    bind = op.get_bind()
    # Idempotent: existing hubs used create_all; new hubs get full schema here.
    Base.metadata.create_all(bind=bind)

    # Ensure additive columns exist on older create_all databases.
    insp = inspect(bind)
    if "users" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("users")}
        statements: list[str] = []
        if "voice_reply_mode" not in cols:
            statements.append(
                "ALTER TABLE users ADD COLUMN voice_reply_mode VARCHAR(16) DEFAULT 'mirror'"
            )
        if "active_conversation_id" not in cols:
            statements.append("ALTER TABLE users ADD COLUMN active_conversation_id UUID")
        if "preferred_model_tier" not in cols:
            statements.append(
                "ALTER TABLE users ADD COLUMN preferred_model_tier VARCHAR(16) DEFAULT 'auto'"
            )
        if "thinking_level" not in cols:
            statements.append(
                "ALTER TABLE users ADD COLUMN thinking_level VARCHAR(16) DEFAULT 'auto'"
            )
        for sql in statements:
            # PostgreSQL IF NOT EXISTS; SQLite CI may skip ALTER — create_all already has cols.
            dialect = bind.dialect.name
            if dialect == "postgresql":
                sql = sql.replace("ADD COLUMN ", "ADD COLUMN IF NOT EXISTS ")
                op.execute(sql)
            elif dialect == "sqlite":
                try:
                    op.execute(sql)
                except Exception:  # noqa: BLE001
                    pass


def downgrade() -> None:
    from ai_hub_core import models  # noqa: F401
    from ai_hub_core.db import Base

    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
