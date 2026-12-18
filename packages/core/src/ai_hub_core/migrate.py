"""Run Alembic migrations programmatically."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config


def _alembic_root() -> Path:
    # packages/core/src/ai_hub_core/migrate.py → packages/core
    return Path(__file__).resolve().parents[2]


def alembic_config(database_url: str | None = None) -> Config:
    root = _alembic_root()
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    if database_url:
        cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


def upgrade_head(database_url: str | None = None) -> None:
    """Apply migrations to head.

    Prefer a dedicated migrate job in production (`AIHUB_AUTO_MIGRATE=0` on API).
    Expand/contract: additive columns first; drop only in a later release (see
    docs/operations/MIGRATIONS.md).
    """
    command.upgrade(alembic_config(database_url), "head")


def current_revision(database_url: str | None = None) -> None:
    """Print Alembic current revision(s) to stdout."""
    command.current(alembic_config(database_url))
