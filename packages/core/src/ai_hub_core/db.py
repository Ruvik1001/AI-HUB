from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from ai_hub_core.config import Settings


class Base(DeclarativeBase):
    pass


_engine = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def init_db(settings: Settings) -> None:
    global _engine, _session_factory
    _engine = create_async_engine(settings.database_url, echo=False, pool_pre_ping=True)
    _session_factory = async_sessionmaker(_engine, expire_on_commit=False)


def get_engine():
    if _engine is None:
        raise RuntimeError("DB not initialized")
    return _engine


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield a session. Hub RLS GUC is set per-request via ``set_hub_rls`` (is_local).

    Do not set ``app.hub_id`` here — missing GUC must fail closed (zero rows).
    Transaction-local GUC clears on commit/rollback so pool reuse cannot leak hubs.
    """
    if _session_factory is None:
        raise RuntimeError("DB not initialized")
    async with _session_factory() as session:
        yield session
