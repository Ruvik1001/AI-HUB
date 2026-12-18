"""PostgreSQL RLS fail-closed integration tests.

Requires a real Postgres with migration 0008 applied and role ``aihub_app``.

Env:
  AIHUB_PG_ADMIN_URL  — superuser DSN for setup (default CI: aihub:aihub@localhost/aihub)
  AIHUB_PG_APP_URL    — app role DSN (default: aihub_app:aihub@localhost/aihub)

Skip when Postgres is unreachable — do not fake PASS.
"""

from __future__ import annotations

import os
import uuid

import pytest
from ai_hub_core.rls import RLS_HUB_TABLES, set_hub_rls
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

pytestmark = pytest.mark.postgres

ADMIN_URL = os.getenv(
    "AIHUB_PG_ADMIN_URL",
    "postgresql+asyncpg://aihub:aihub@127.0.0.1:5432/aihub",
)
APP_URL = os.getenv(
    "AIHUB_PG_APP_URL",
    "postgresql+asyncpg://aihub_app:aihub@127.0.0.1:5432/aihub",
)


async def _pg_reachable(url: str) -> bool:
    try:
        eng = create_async_engine(url, pool_pre_ping=True)
        async with eng.connect() as conn:
            await conn.execute(text("SELECT 1"))
        await eng.dispose()
        return True
    except Exception:  # noqa: BLE001
        return False


@pytest.fixture
async def app_factory():
    if not await _pg_reachable(ADMIN_URL):
        pytest.skip(f"Postgres admin unreachable: {ADMIN_URL}")
    if not await _pg_reachable(APP_URL):
        pytest.skip(
            f"Postgres aihub_app unreachable: {APP_URL} — run migration 0008 + ensure_app_db_role"
        )
    eng = create_async_engine(APP_URL, pool_pre_ping=True)
    factory = async_sessionmaker(eng, expire_on_commit=False)
    yield factory
    await eng.dispose()


@pytest.fixture
async def admin_factory():
    if not await _pg_reachable(ADMIN_URL):
        pytest.skip(f"Postgres admin unreachable: {ADMIN_URL}")
    eng = create_async_engine(ADMIN_URL, pool_pre_ping=True)
    factory = async_sessionmaker(eng, expire_on_commit=False)
    yield factory
    await eng.dispose()


@pytest.mark.asyncio
async def test_policy_sql_is_fail_closed(admin_factory):
    async with admin_factory() as session:
        exists = (
            await session.execute(text("SELECT to_regclass('public.projects')"))
        ).scalar_one()
        if exists is None:
            pytest.skip("projects table missing — apply alembic upgrade first")
        row = await session.execute(
            text(
                """
                SELECT pg_get_expr(polqual, polrelid)
                FROM pg_policy
                WHERE polname = 'hub_isolation'
                  AND polrelid = 'projects'::regclass
                """
            )
        )
        expr = row.scalar_one_or_none()
        if expr is None:
            pytest.skip("hub_isolation policy missing — apply alembic 0008")
        assert "IS NOT NULL" in (expr or "").upper()


@pytest.mark.asyncio
async def test_missing_hub_context_blocks_select(app_factory):
    async with app_factory() as session:
        n = (await session.execute(text("SELECT count(*) FROM projects"))).scalar_one()
        assert int(n) == 0
        n_users = (await session.execute(text("SELECT count(*) FROM users"))).scalar_one()
        assert int(n_users) == 0


@pytest.mark.asyncio
async def test_cross_hub_isolation_read_write_delete(app_factory, admin_factory):
    hub_a = f"rls-a-{uuid.uuid4().hex[:8]}"
    hub_b = f"rls-b-{uuid.uuid4().hex[:8]}"
    proj_id = uuid.uuid4()
    owner = uuid.uuid4()

    async with admin_factory() as admin:
        await admin.execute(
            text(
                """
                INSERT INTO projects (
                  id, hub_id, owner_user_id, name, mode, local_alias, upload_mode, meta, created_at
                ) VALUES (
                  :id, :hub, :owner, 'secret-a', 'local', '/tmp/a', 'snippets', '{}'::json, NOW()
                )
                """
            ),
            {"id": proj_id, "hub": hub_a, "owner": owner},
        )
        await admin.commit()

    async with app_factory() as session:
        await set_hub_rls(session, hub_b)
        n = (
            await session.execute(
                text("SELECT count(*) FROM projects WHERE id = :id"),
                {"id": proj_id},
            )
        ).scalar_one()
        assert int(n) == 0
        await session.execute(
            text("UPDATE projects SET name = 'hacked' WHERE id = :id"),
            {"id": proj_id},
        )
        await session.execute(text("DELETE FROM projects WHERE id = :id"), {"id": proj_id})
        await session.commit()

    async with app_factory() as session:
        await set_hub_rls(session, hub_a)
        row = (
            await session.execute(
                text("SELECT name FROM projects WHERE id = :id"),
                {"id": proj_id},
            )
        ).scalar_one_or_none()
        assert row == "secret-a"

    async with app_factory() as session:
        await set_hub_rls(session, hub_a)
        await session.execute(text("DELETE FROM projects WHERE id = :id"), {"id": proj_id})
        await session.commit()


@pytest.mark.asyncio
async def test_pool_reuse_does_not_leak_hub(app_factory):
    async with app_factory() as session:
        await set_hub_rls(session, "hub-leak-1")
        await session.commit()
    async with app_factory() as session2:
        n = (await session2.execute(text("SELECT count(*) FROM projects"))).scalar_one()
        assert int(n) == 0


@pytest.mark.asyncio
async def test_aihub_app_is_not_superuser(app_factory):
    async with app_factory() as session:
        row = (
            await session.execute(
                text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
            )
        ).one()
        assert row[0] is False
        assert row[1] is False


@pytest.mark.asyncio
async def test_rls_tables_have_force(admin_factory):
    async with admin_factory() as session:
        for table in ("users", "projects", "tasks", "mcp_grants"):
            if table not in RLS_HUB_TABLES:
                continue
            reg = (
                await session.execute(text("SELECT to_regclass(:t)"), {"t": f"public.{table}"})
            ).scalar_one()
            if reg is None:
                continue
            forced = (
                await session.execute(
                    text(
                        """
                        SELECT relforcerowsecurity FROM pg_class
                        WHERE oid = to_regclass(:t)
                        """
                    ),
                    {"t": f"public.{table}"},
                )
            ).scalar_one()
            assert forced is True, f"{table} must FORCE ROW LEVEL SECURITY"
