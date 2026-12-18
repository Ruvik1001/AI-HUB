"""GitHub Issue → tested Draft PR — no theater, no auto-merge."""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid

import pytest
from ai_hub_core.db import Base, get_engine
from ai_hub_core.models import Role, Task, User
from ai_hub_integrations.connection_service import ConnectionService
from ai_hub_integrations.github_workflow import run_issue_to_draft_pr
from ai_hub_integrations.task_handlers import ensure_handlers_registered
from ai_hub_tasks.handlers import run_handler
from ai_hub_tasks.service import TaskStatus
from sqlalchemy import select

ensure_handlers_registered()

AC = (
    "Acceptance criteria:\n- greet returns hello, name\n"
    "Expected behavior documented for coding agent.\n"
)


@pytest.fixture()
async def session(tmp_path, monkeypatch):
    monkeypatch.setenv("AIHUB_INTEGRATIONS_MOCK", "1")
    monkeypatch.setenv("AIHUB_CODING_USE_FIXTURE", "1")
    monkeypatch.setenv("INTEGRATION_SECRET_KEY", "test-integration-secret-key-please-change")
    db = tmp_path / "gh.db"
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


@pytest.mark.asyncio
async def test_mock_workflow_requires_tests_and_is_draft_only():
    r = await run_issue_to_draft_pr(
        owner="acme",
        repo="demo",
        issue_number=9,
        issue_title="Fix login",
        issue_body=AC,
        mock=True,
    )
    assert r.ok is True
    assert r.mock is True
    assert r.data["draft"] is True
    assert r.data["merged"] is False
    assert r.data["tests_run"] is True
    assert r.data["tests_passed"] is True
    assert r.data["branch"].startswith("aihub/issue-9-")
    assert "src/app.py" in r.data["files"]


@pytest.mark.asyncio
async def test_missing_token_without_fixture_live_clone_fails(monkeypatch):
    monkeypatch.delenv("AIHUB_INTEGRATIONS_MOCK", raising=False)
    monkeypatch.delenv("AIHUB_CODING_USE_FIXTURE", raising=False)
    monkeypatch.setenv("AIHUB_CODING_LIVE_CLONE", "1")
    monkeypatch.setenv("AIHUB_GITHUB_REPO_ALLOWLIST", "acme/demo")
    r = await run_issue_to_draft_pr(
        owner="acme",
        repo="demo",
        issue_number=1,
        issue_title="x",
        issue_body=AC,
        access_token=None,
        mock=False,
    )
    assert r.ok is False
    assert r.error in {"github_token_required", "live_clone_not_configured", "agent_implement_unavailable"}


@pytest.mark.asyncio
async def test_handler_registers_and_returns_pr_payload(monkeypatch):
    monkeypatch.setenv("AIHUB_INTEGRATIONS_MOCK", "1")
    monkeypatch.setenv("AIHUB_CODING_USE_FIXTURE", "1")
    out = await run_handler(
        "github_issue_draft_pr",
        {
            "owner": "acme",
            "repo": "demo",
            "issue_number": 3,
            "issue_title": "Triage me",
            "issue_body": AC,
        },
    )
    assert out["ok"] is True
    assert out["mock"] is True
    assert out["draft"] is True
    assert out["merged"] is False
    assert out["tests_run"] is True
    assert out.get("pr_url")
    assert out["handler"] == "github_issue_draft_pr"


@pytest.mark.asyncio
async def test_handler_missing_fields_fails():
    out = await run_handler("github_issue_draft_pr", {"owner": "acme"})
    assert out["ok"] is False
    assert out["error"] == "owner_repo_issue_required"


@pytest.mark.asyncio
async def test_webhook_intake_uses_draft_pr_handler_and_approval(session):
    s, user = session
    svc = ConnectionService(s, "hub-test", user.id)
    start = await svc.start_oauth(provider="github", redirect_uri="http://localhost/cb")
    conn = await svc.complete_oauth(state=start["state"], code="mock_draft")
    cid = uuid.UUID(conn["id"])

    payload = {
        "action": "opened",
        "issue": {
            "number": 42,
            "title": "Need draft PR",
            "body": AC,
            "html_url": "https://github.com/acme/demo/issues/42",
            "state": "open",
            "user": {"login": "alice"},
        },
        "repository": {"full_name": "acme/demo"},
    }
    body = json.dumps(payload).encode()
    secret = "mock"
    headers = {
        "X-Hub-Signature-256": "sha256="
        + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest(),
        "X-GitHub-Delivery": "deliv-draft-1",
    }
    out = await svc.ingest_webhook(
        provider="github",
        headers=headers,
        body=body,
        event_type="issues",
        payload=payload,
        webhook_secret=secret,
        connection_id=cid,
    )
    assert out["ok"] and not out.get("deduped")
    tid = out["task"]["task_id"]
    assert out["task"]["status"] == TaskStatus.WAITING_APPROVAL.value

    q = await s.execute(select(Task).where(Task.id == uuid.UUID(tid)))
    task = q.scalar_one()
    cp = task.checkpoint or {}
    assert cp.get("handler") == "github_issue_draft_pr"
    assert cp.get("payload", {}).get("issue_number") == 42
    assert cp.get("payload", {}).get("owner") == "acme"
    assert cp.get("payload", {}).get("repo") == "demo"
    assert "access_token" not in (cp.get("payload") or {})
    await s.commit()
