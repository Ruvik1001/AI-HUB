"""Run Alembic migrations programmatically."""

from __future__ import annotations

import os
from pathlib import Path

from alembic import command
from alembic.config import Config

# Fixed advisory lock key for concurrent migrate protection (Postgres).
_MIGRATE_LOCK_KEY = 0x41494855424D4947  # "AIHUBMIG" truncated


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


def _with_pg_advisory_lock(database_url: str | None, fn) -> None:
    """Serialize migrate jobs on Postgres; no-op lock for SQLite / missing URL."""
    url = database_url or os.getenv("DATABASE_URL") or ""
    if "postgresql" not in url and "postgres" not in url:
        fn()
        return
    # Sync URL for SQLAlchemy advisory lock (psycopg3 dialect; Alembic itself may stay asyncpg)
    sync_url = url.replace("postgresql+asyncpg://", "postgresql+psycopg://").replace(
        "postgres+asyncpg://", "postgresql+psycopg://"
    )
    if sync_url.startswith("postgresql://"):
        sync_url = "postgresql+psycopg://" + sync_url.removeprefix("postgresql://")
    elif sync_url.startswith("postgres://"):
        sync_url = "postgresql+psycopg://" + sync_url.removeprefix("postgres://")
    from sqlalchemy import create_engine, text

    engine = create_engine(sync_url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            got = conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": _MIGRATE_LOCK_KEY}).scalar()
            if not got:
                raise RuntimeError(
                    "migrate_lock_busy: another migrate holds pg_advisory_lock; "
                    "do not run concurrent migrations"
                )
            try:
                conn.commit()
                fn()
            finally:
                conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _MIGRATE_LOCK_KEY})
                conn.commit()
    finally:
        engine.dispose()


def upgrade_head(database_url: str | None = None) -> None:
    """Apply migrations to head.

    Prefer a dedicated migrate job in production (`AIHUB_AUTO_MIGRATE=0` on API).
    Concurrent migrate jobs take a Postgres advisory lock (fail if busy).
    Expand/contract: additive columns first; drop only in a later release (see
    docs/operations/MIGRATIONS.md).
    """

    def _run() -> None:
        command.upgrade(alembic_config(database_url), "head")

    _with_pg_advisory_lock(database_url, _run)


def current_revision(database_url: str | None = None) -> None:
    """Print Alembic current revision(s) to stdout."""
    command.current(alembic_config(database_url))
