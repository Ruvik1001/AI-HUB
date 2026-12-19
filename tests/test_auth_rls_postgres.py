"""Live Postgres auth under fail-closed RLS as ``aihub_app`` (G-P0-01).

Proves register / login / refresh succeed when the API uses the least-privilege
role and sets ``app.hub_id`` on unauthenticated auth transactions.

Skip when Postgres/`aihub_app` unreachable — do not fake PASS.
"""

from __future__ import annotations

import os
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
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
    except Exception:  # noqa: BLE001
        return False
    return True


@pytest.fixture
async def auth_client(monkeypatch):
    if not await _pg_reachable(ADMIN_URL):
        pytest.skip(f"Postgres admin unreachable: {ADMIN_URL}")
    if not await _pg_reachable(APP_URL):
        pytest.skip(
            f"Postgres aihub_app unreachable: {APP_URL} — run migration 0008+ + ensure_app_db_role"
        )

    import ai_hub_core.db as db_mod
    from ai_hub_core.config import Settings

    # Dedicated hubs allow only the first register — unique hub per test run.
    hub_id = f"auth-rls-{uuid.uuid4().hex[:10]}"
    monkeypatch.setenv("DATABASE_URL", APP_URL)
    monkeypatch.setenv("HUB_ID", hub_id)
    monkeypatch.setenv("HUB_MODE", "dedicated")
    monkeypatch.setenv("JWT_SECRET", "auth-rls-test-secret-at-least-32-bytes!!")
    monkeypatch.setenv("LLM_MOCK", "1")
    monkeypatch.setenv("AIHUB_ALLOW_INLINE_TASKS", "1")
    monkeypatch.setenv("AIHUB_AUTO_MIGRATE", "0")
    monkeypatch.setenv("AIHUB_SKIP_DB_ROLE_PREFLIGHT", "1")
    monkeypatch.delenv("AIHUB_ALLOW_SHARED_MULTI_TENANT", raising=False)

    settings = Settings(
        database_url=APP_URL,
        hub_id=hub_id,
        hub_mode="dedicated",
        jwt_secret="auth-rls-test-secret-at-least-32-bytes!!",
    )
    db_mod._engine = None
    db_mod._session_factory = None
    db_mod.init_db(settings)

    from ai_hub_api.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac, hub_id

    if db_mod._engine is not None:
        await db_mod._engine.dispose()
    db_mod._engine = None
    db_mod._session_factory = None


@pytest.mark.asyncio
async def test_register_login_refresh_as_aihub_app(auth_client):
    """Acceptance for G-P0-01: auth paths work under aihub_app + fail-closed RLS."""
    client, _hub = auth_client
    email = f"auth-rls-{uuid.uuid4().hex[:10]}@example.com"
    password = "password123"

    # Prove role is least-privilege (not superuser) on the same DSN the API uses
    eng = create_async_engine(APP_URL, pool_pre_ping=True)
    async with eng.connect() as conn:
        row = (
            await conn.execute(
                text(
                    "SELECT current_user, rolsuper, rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            )
        ).one()
        assert row[0] == "aihub_app"
        assert row[1] is False
        assert row[2] is False
    await eng.dispose()

    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": "AuthRLS"},
    )
    assert reg.status_code == 200, reg.text
    body = reg.json()
    assert body["access_token"]
    assert body["refresh_token"]

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    refresh_tok = login.json()["refresh_token"]

    refreshed = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_tok},
    )
    assert refreshed.status_code == 200, refreshed.text
    access = refreshed.json()["access_token"]

    me = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {access}"},
    )
    assert me.status_code == 200, me.text
    assert me.json()["email"] == email


@pytest.mark.asyncio
async def test_login_without_rls_helper_would_see_empty_users(auth_client):
    """Regression guard: aihub_app with no GUC cannot see users (fail-closed)."""
    _client, _hub = auth_client
    eng = create_async_engine(APP_URL, pool_pre_ping=True)
    factory = async_sessionmaker(eng, expire_on_commit=False)
    async with factory() as session:
        n = (await session.execute(text("SELECT count(*) FROM users"))).scalar_one()
        assert int(n) == 0
    await eng.dispose()
