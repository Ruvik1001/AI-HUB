"""Secrets test endpoint must not claim live connectivity."""

from __future__ import annotations

import os
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

os.environ["LLM_MOCK"] = "1"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite://"
os.environ["JWT_SECRET"] = "test-secret-at-least-32-bytes-long!!"
os.environ["HUB_ID"] = "test"
os.environ["HUB_MODE"] = "shared"
os.environ["AIHUB_ALLOW_SHARED_MULTI_TENANT"] = "1"
os.environ.setdefault("AIHUB_DEPLOYMENT_VERSION", "test-deploy-1")

import ai_hub_core.db as db_mod
from ai_hub_core.auth import hash_password
from ai_hub_core.db import Base
from ai_hub_core.models import Role, User


@pytest.mark.asyncio
async def test_secrets_test_is_format_only_not_live():
    eng = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_mod._engine = eng
    db_mod._session_factory = async_sessionmaker(eng, expire_on_commit=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    email = f"owner-{uuid.uuid4().hex[:8]}@ex.com"
    async with db_mod._session_factory() as session:
        session.add(
            User(
                hub_id="test",
                email=email,
                password_hash=hash_password("password123"),
                display_name="Owner",
                role=Role.OWNER,
            )
        )
        await session.commit()

    from ai_hub_api.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        login = await ac.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "password123"},
        )
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        res = await ac.post(
            "/api/v1/secrets/test",
            headers={"Authorization": f"Bearer {token}"},
            json={"provider": "openrouter", "value": "sk-test-long-enough"},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["ok"] is True
        assert body.get("live_connect") is False
        assert body.get("persisted") is False
        assert "live" in body["message"].lower() or "format" in body["message"].lower()

    await eng.dispose()
    db_mod._engine = None
    db_mod._session_factory = None
