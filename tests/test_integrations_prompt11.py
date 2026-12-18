"""Prompt 11 — PKCE, health-before-connected, webhooks, calendar idempotency, isolation."""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid

import pytest
from ai_hub_core.db import Base, get_engine
from ai_hub_core.models import Role, User
from ai_hub_integrations.connection_service import ConnectionService
from ai_hub_integrations.oauth_flow import pkce_challenge
from ai_hub_integrations.registry import NOT_SHIPPED, catalog_with_gaps, list_connectors
from ai_hub_integrations.webhook_security import (
    github_signature_ok,
    linear_signature_ok,
    replay_too_old,
)


@pytest.fixture()
async def session(tmp_path, monkeypatch):
    monkeypatch.setenv("AIHUB_INTEGRATIONS_MOCK", "1")
    monkeypatch.setenv("INTEGRATION_SECRET_KEY", "test-integration-secret-key-please-change")
    db = tmp_path / "int11.db"
    url = f"sqlite+aiosqlite:///{db}"
    monkeypatch.setenv("DATABASE_URL", url)
    import ai_hub_core.db as dbmod

    dbmod._engine = None
    dbmod._session_factory = None
    from ai_hub_core.config import Settings
    from ai_hub_core.db import init_db

    settings = Settings(database_url=url, hub_id="hub-test", jwt_secret="jwt-test-secret")
    init_db(settings)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    from ai_hub_core.db import _session_factory

    assert _session_factory
    async with _session_factory() as s:
        u1 = User(
            hub_id="hub-test",
            email="a@test.local",
            password_hash="x",
            display_name="A",
            role=Role.OWNER,
        )
        u2 = User(
            hub_id="hub-test",
            email="b@test.local",
            password_hash="x",
            display_name="B",
            role=Role.MEMBER,
        )
        s.add_all([u1, u2])
        await s.commit()
        await s.refresh(u1)
        await s.refresh(u2)
        yield s, u1, u2


def test_catalog_readiness_and_not_shipped():
    cats = {c["provider_id"]: c for c in list_connectors(mock=True)}
    assert cats["github"]["category"] == "repository"
    assert cats["linear"]["category"] == "tracker"
    assert cats["google_calendar"]["category"] == "calendar"
    assert cats["meeting"]["category"] == "meeting"
    assert cats["telegram_notify"]["category"] == "notify"
    assert cats["github"]["live_e2e"] == "not_run"
    assert cats["linear"]["readiness"] == "experimental"
    gaps = {n["provider_id"] for n in NOT_SHIPPED}
    assert {"gitlab", "jira", "slack", "email", "microsoft_graph"} <= gaps
    full = catalog_with_gaps(mock=True)
    assert full["policy"]["connected_requires_health"] is True


@pytest.mark.asyncio
async def test_oauth_pkce_in_authorize_url(session):
    s, u1, _u2 = session
    svc = ConnectionService(s, "hub-test", u1.id)
    start = await svc.start_oauth(provider="github", redirect_uri="http://localhost/cb")
    assert start["pkce"] is True
    assert start["code_challenge"]
    assert "code_challenge=" in start["authorize_url"]
    assert "code_challenge_method=S256" in start["authorize_url"]
    # S256 challenge is base64url without padding
    assert "=" not in start["code_challenge"]
    assert len(pkce_challenge("verifier-sample-value-for-length-ok")) >= 40
    await s.commit()


@pytest.mark.asyncio
async def test_connected_only_after_health(session):
    s, u1, _u2 = session
    svc = ConnectionService(s, "hub-test", u1.id)
    start = await svc.start_oauth(provider="github", redirect_uri="http://localhost/cb")
    conn = await svc.complete_oauth(state=start["state"], code="mock_health")
    assert conn["status"] == "connected"
    assert conn["health"]["ok"] is True
    diag = await svc.diagnostics(uuid.UUID(conn["id"]))
    assert diag["permission_test"]["ok"] is True
    blob = json.dumps(diag)
    assert "gho_mock" not in blob
    assert '"access_token":' not in blob  # raw secret key never serialized
    await s.commit()


@pytest.mark.asyncio
async def test_multi_user_isolation(session):
    s, u1, u2 = session
    svc1 = ConnectionService(s, "hub-test", u1.id)
    start = await svc1.start_oauth(provider="linear", redirect_uri="http://localhost/cb")
    conn = await svc1.complete_oauth(state=start["state"], code="mock_u1")
    cid = uuid.UUID(conn["id"])
    svc2 = ConnectionService(s, "hub-test", u2.id)
    assert await svc2.get(cid) is None
    r = await svc2.execute(cid, "list_tracker_issues", {})
    assert r.ok is False
    assert r.error == "connection_not_found"
    await s.commit()


def test_webhook_tamper_and_replay():
    body = b'{"ok":true}'
    secret = "wh"
    good = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert github_signature_ok(body=body, signature_header=good, secret=secret)
    assert not github_signature_ok(body=body + b"x", signature_header=good, secret=secret)
    assert not github_signature_ok(body=body, signature_header=good, secret="other")
    lin = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert linear_signature_ok(body=body, signature_header=lin, secret=secret)
    assert not linear_signature_ok(body=body, signature_header="dead", secret=secret)
    assert replay_too_old(timestamp_sec=1.0, max_age_sec=60, now=1000.0) is True
    assert replay_too_old(timestamp_sec=990.0, max_age_sec=60, now=1000.0) is False


@pytest.mark.asyncio
async def test_calendar_idempotent_create(session):
    s, u1, _ = session
    svc = ConnectionService(s, "hub-test", u1.id)
    start = await svc.start_oauth(provider="google_calendar", redirect_uri="http://localhost/cb")
    conn = await svc.complete_oauth(state=start["state"], code="mock_cal2")
    cid = uuid.UUID(conn["id"])
    a = await svc.execute(
        cid,
        "create_calendar_event",
        {
            "title": "Sync",
            "idempotency_key": "client-key-1",
            "timeZone": "Europe/Moscow",
            "recurrence": ["RRULE:FREQ=WEEKLY"],
        },
        approved=True,
    )
    b = await svc.execute(
        cid,
        "create_calendar_event",
        {"title": "Sync", "idempotency_key": "client-key-1", "timeZone": "Europe/Moscow"},
        approved=True,
    )
    assert a.ok and b.ok
    assert a.data["id"] == b.data["id"] == "evt_client-key-1"
    assert a.data["timeZone"] == "Europe/Moscow"
    await s.commit()


@pytest.mark.asyncio
async def test_telegram_notify_mock_health(session):
    s, u1, _ = session
    from ai_hub_core.models import IntegrationConnection
    from ai_hub_integrations.secret_box import encrypt_token_blob

    row = IntegrationConnection(
        hub_id="hub-test",
        user_id=u1.id,
        provider="telegram_notify",
        status="connected",
        scopes=["notify:send"],
        external_account_id="mock-bot",
        secret_blob=encrypt_token_blob({"access_token": "tg_mock_bot"}),
        meta={},
    )
    s.add(row)
    await s.flush()
    svc = ConnectionService(s, "hub-test", u1.id)
    r = await svc.execute(row.id, "health", {})
    assert r.ok is True
    await s.commit()
