"""Integration framework — OAuth mock, secrets, webhooks, idempotency, approvals."""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid

import pytest
from ai_hub_core.db import Base, get_engine
from ai_hub_core.models import IntegrationConnection, Role, User
from ai_hub_integrations.connection_service import ConnectionService
from ai_hub_integrations.registry import list_connectors
from ai_hub_integrations.secret_box import (
    decrypt_token_blob,
    encrypt_token_blob,
    public_token_meta,
    redact_dict,
)
from ai_hub_integrations.task_handlers import ensure_handlers_registered
from ai_hub_integrations.webhook_security import github_signature_ok

ensure_handlers_registered()


@pytest.fixture()
async def session(tmp_path, monkeypatch):
    monkeypatch.setenv("AIHUB_INTEGRATIONS_MOCK", "1")
    monkeypatch.setenv("INTEGRATION_SECRET_KEY", "test-integration-secret-key-please-change")
    db = tmp_path / "int.db"
    url = f"sqlite+aiosqlite:///{db}"
    monkeypatch.setenv("DATABASE_URL", url)
    # reset engine
    import ai_hub_core.db as dbmod

    dbmod._engine = None
    dbmod._session_factory = None
    init_db = __import__("ai_hub_core.db", fromlist=["init_db"]).init_db
    from ai_hub_core.config import Settings

    settings = Settings(database_url=url, hub_id="hub-test", jwt_secret="jwt-test-secret")
    init_db(settings)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    from ai_hub_core.db import _session_factory

    assert _session_factory
    async with _session_factory() as s:
        user = User(
            hub_id="hub-test",
            email="owner@test.local",
            password_hash="x",
            display_name="Owner",
            role=Role.OWNER,
        )
        s.add(user)
        await s.commit()
        await s.refresh(user)
        yield s, user


def test_catalog_includes_verticals():
    cats = {c["provider_id"] for c in list_connectors(mock=True)}
    assert {"github", "linear", "google_calendar", "meeting"} <= cats


def test_secret_box_roundtrip_and_redaction():
    blob = encrypt_token_blob({"access_token": "secret-token", "refresh_token": "r", "scope": "repo"})
    assert "secret-token" not in blob
    data = decrypt_token_blob(blob)
    assert data["access_token"] == "secret-token"
    pub = public_token_meta(data)
    assert pub["has_access_token"] is True
    assert "access_token" not in pub
    assert redact_dict({"access_token": "x", "ok": 1})["access_token"] == "***"


def test_github_signature():
    body = b'{"action":"opened"}'
    secret = "whsec"
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert github_signature_ok(body=body, signature_header=sig, secret=secret)
    assert not github_signature_ok(body=body, signature_header="sha256=dead", secret=secret)


@pytest.mark.asyncio
async def test_oauth_mock_github_and_execute_approval(session):
    s, user = session
    svc = ConnectionService(s, "hub-test", user.id)
    start = await svc.start_oauth(
        provider="github",
        redirect_uri="http://localhost/cb",
        scopes=["read:user", "repo"],
    )
    assert "state" in start
    conn = await svc.complete_oauth(state=start["state"], code="mock_abc")
    assert conn["status"] == "connected"
    assert conn["token"]["has_access_token"] is True
    assert "gho_" not in json.dumps(conn)

    cid = uuid.UUID(conn["id"])
    # write without approval
    r = await svc.execute(cid, "create_issue", {"owner": "acme", "repo": "demo", "title": "x"})
    assert r.requires_approval is True
    assert r.ok is False
    # with approval
    r2 = await svc.execute(cid, "create_issue", {"owner": "acme", "repo": "demo", "title": "x"}, approved=True)
    assert r2.ok is True
    assert r2.data.get("number") == 42

    # read path
    r3 = await svc.execute(cid, "list_repos", {})
    assert r3.ok and r3.data.get("repos")

    await s.commit()


@pytest.mark.asyncio
async def test_webhook_idempotent_task(session):
    s, user = session
    svc = ConnectionService(s, "hub-test", user.id)
    start = await svc.start_oauth(provider="github", redirect_uri="http://localhost/cb")
    conn = await svc.complete_oauth(state=start["state"], code="mock_wh")
    cid = uuid.UUID(conn["id"])

    payload = {
        "action": "opened",
        "issue": {
            "number": 9,
            "title": "From webhook",
            "body": "hello",
            "html_url": "https://github.com/acme/demo/issues/9",
            "state": "open",
            "user": {"login": "alice"},
        },
        "repository": {"full_name": "acme/demo"},
    }
    body = json.dumps(payload).encode()
    secret = "mock"
    delivery = "deliv-1"
    headers = {
        "X-Hub-Signature-256": "sha256="
        + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest(),
        "X-GitHub-Delivery": delivery,
    }
    # mock connector accepts secret mock without real sig when secret==mock — still pass real sig
    out1 = await svc.ingest_webhook(
        provider="github",
        headers=headers,
        body=body,
        event_type="issues",
        payload=payload,
        webhook_secret=secret,
        connection_id=cid,
    )
    assert out1["ok"] and not out1.get("deduped")
    assert out1["task"]["task_id"]
    out2 = await svc.ingest_webhook(
        provider="github",
        headers=headers,
        body=body,
        event_type="issues",
        payload=payload,
        webhook_secret=secret,
        connection_id=cid,
    )
    assert out2["deduped"] is True
    await s.commit()


@pytest.mark.asyncio
async def test_revoke_and_reauth_scopes(session):
    s, user = session
    svc = ConnectionService(s, "hub-test", user.id)
    start = await svc.start_oauth(provider="linear", redirect_uri="http://localhost/cb")
    conn = await svc.complete_oauth(state=start["state"], code="mock_lin")
    cid = uuid.UUID(conn["id"])
    # strip scopes to simulate expired
    row = await svc.get(cid)
    assert row
    row.scopes = []
    await s.flush()
    await svc.execute(cid, "list_tracker_issues", {})
    # mock tokens still work via mock path — force non-mock by clearing mock prefix
    # For linear mock access still starts with lin_mock — execute uses mock path.
    # Explicitly mark reauth by revoke
    await svc.revoke(cid)
    r2 = await svc.execute(cid, "list_tracker_issues", {})
    assert r2.ok is False
    assert r2.error in {"connection_revoked", "reauth_required"} or r2.reauth_required
    await s.commit()


@pytest.mark.asyncio
async def test_meeting_consent_gate(session):
    s, user = session
    # Manual meeting connection without OAuth
    from ai_hub_integrations.secret_box import encrypt_token_blob

    row = IntegrationConnection(
        hub_id="hub-test",
        user_id=user.id,
        provider="meeting",
        status="connected",
        scopes=["meeting_transcript:read"],
        external_account_id="local",
        secret_blob=encrypt_token_blob({"access_token": "meet_mock"}),
        meta={},
    )
    s.add(row)
    await s.flush()
    svc = ConnectionService(s, "hub-test", user.id)
    r = await svc.execute(row.id, "ingest_transcript", {"summary": "x"}, approved=True)
    assert r.ok is False
    assert r.error == "transcript_consent_required"
    row.meta = {"transcript_consent": True}
    await s.flush()
    r2 = await svc.execute(row.id, "ingest_transcript", {"summary": "x"}, approved=True)
    assert r2.ok is True
    assert r2.data["action_items"][0]["status"] == "draft_pending_user_edit"
    await s.commit()


@pytest.mark.asyncio
async def test_calendar_invite_confirmation(session):
    s, user = session
    svc = ConnectionService(s, "hub-test", user.id)
    start = await svc.start_oauth(provider="google_calendar", redirect_uri="http://localhost/cb")
    conn = await svc.complete_oauth(state=start["state"], code="mock_cal")
    cid = uuid.UUID(conn["id"])
    r = await svc.execute(
        cid,
        "create_calendar_event",
        {"title": "Sync", "send_updates": "all"},
        approved=True,
    )
    # even approved, external invite needs _invite_confirmed
    assert r.ok is False
    assert r.error == "invite_confirmation_required"
    r2 = await svc.execute(
        cid,
        "create_calendar_event",
        {"title": "Sync", "send_updates": "all", "_invite_confirmed": True},
        approved=True,
    )
    assert r2.ok is True
    await s.commit()
