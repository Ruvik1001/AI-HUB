"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-03-16
"""

from collections.abc import Sequence

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Tables are created via SQLAlchemy metadata.create_all in API lifespan for v0.1.
    # This revision marks the baseline for future Alembic migrations.
    pass


def downgrade() -> None:
    pass
