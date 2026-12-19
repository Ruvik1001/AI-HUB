"""Wait/monitor jobs, BYO providers, computer-use grants."""

from __future__ import annotations

import asyncio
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
os.environ["AIHUB_APPROVALS_MEMORY"] = "1"
os.environ["AIHUB_ALLOW_INLINE_TASKS"] = "1"
os.environ["AIHUB_SKIP_ARQ"] = "1"

import ai_hub_core.db as db_mod
from ai_hub_agents.device_gateway.gateway import reset_gateway_for_tests
from ai_hub_core.auth import hash_password
from ai_hub_core.db import Base
from ai_hub_core.models import Role, User
from ai_hub_llm.safety import validate_provider_base_url


@pytest.fixture
async def client():
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_mod._engine = engine
    db_mod._session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    from ai_hub_api.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    await engine.dispose()
    db_mod._engine = None
    db_mod._session_factory = None


async def _token(client: AsyncClient) -> str:
    email = f"u-{uuid.uuid4().hex[:8]}@ex.com"
    password = "password123"
    assert db_mod._session_factory
    async with db_mod._session_factory() as session:
        session.add(
            User(
                hub_id="test",
                email=email,
                password_hash=hash_password(password),
                display_name="u",
                role=Role.OWNER,
            )
        )
        await session.commit()
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return login.json()["access_token"]


def test_lan_provider_requires_consent_flag():
    ok, err = validate_provider_base_url("http://192.168.1.20:11434/v1")
    assert ok is False
    ok2, _ = validate_provider_base_url(
        "http://192.168.1.20:11434/v1",
        allow_http_local=True,
        allow_lan=True,
    )
    assert ok2 is True
    blocked, reason = validate_provider_base_url(
        "http://169.254.169.254/latest",
        allow_lan=True,
        allow_http_local=True,
    )
    assert blocked is False
    assert reason == "blocked_host"


@pytest.mark.asyncio
async def test_user_provider_crud_hides_secret(client):
    tok = await _token(client)
    headers = {"Authorization": f"Bearer {tok}"}
    created = await client.post(
        "/api/v1/user-providers",
        headers=headers,
        json={
            "name": "lab-lan",
            "kind": "lan",
            "base_url": "http://192.168.1.20:11434/v1",
            "models": ["llama"],
            "api_key": "sk-test-secret-value",
            "allow_lan": True,
        },
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["has_api_key"] is True
    assert "sk-test-secret-value" not in created.text
    listed = await client.get("/api/v1/user-providers", headers=headers)
    assert listed.status_code == 200
    assert listed.json()[0]["name"] == "lab-lan"
    chat = await client.post(
        "/api/v1/chat",
        headers=headers,
        json={"message": "hello lan", "user_provider_id": body["id"]},
    )
    assert chat.status_code == 200, chat.text
    assert "hello lan" in chat.json()["reply"]
    deleted = await client.delete(f"/api/v1/user-providers/{body['id']}", headers=headers)
    assert deleted.status_code == 200


@pytest.mark.asyncio
async def test_wait_and_monitor_echo_task(client):
    tok = await _token(client)
    headers = {"Authorization": f"Bearer {tok}"}
    created = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "wait-me", "needs_confirmation": False, "handler": "echo"},
    )
    assert created.status_code == 200, created.text
    tid = created.json()["id"]
    await client.post(f"/api/v1/tasks/{tid}/run", headers=headers)
    waited = await client.post(f"/api/v1/tasks/{tid}/wait?timeout=15", headers=headers)
    assert waited.status_code == 200, waited.text
    body = waited.json()
    assert body["wait"]["mode"] == "wait"
    assert body["status"] in {"completed", "queued", "running", "failed"}
    events = await client.get(f"/api/v1/tasks/{tid}/events?timeout=5", headers=headers)
    assert events.status_code == 200
    assert "text/event-stream" in events.headers.get("content-type", "")
    assert "status" in events.text or "done" in events.text


@pytest.mark.asyncio
async def test_computer_use_default_off_and_consent(client):
    tok = await _token(client)
    headers = {"Authorization": f"Bearer {tok}"}
    policy = await client.get("/api/v1/computer-use/policy", headers=headers)
    assert policy.status_code == 200
    assert policy.json()["enabled_by_default"] is False
    assert policy.json()["runs_inside_api"] is False
    denied = await client.post(
        "/api/v1/computer-use/grants",
        headers=headers,
        json={"consent": False, "allowlist": ["Notepad"]},
    )
    assert denied.status_code == 400
    granted = await client.post(
        "/api/v1/computer-use/grants",
        headers=headers,
        json={"consent": True, "allowlist": ["Notepad"], "device_id": "local"},
    )
    assert granted.status_code == 200, granted.text
    gid = granted.json()["id"]
    revoked = await client.post(f"/api/v1/computer-use/grants/{gid}/revoke", headers=headers)
    assert revoked.status_code == 200
    assert revoked.json()["enabled"] is False


@pytest.mark.asyncio
async def test_chat_routes_owner_turn_to_paired_node(client):
    reset_gateway_for_tests()
    tok = await _token(client)
    headers = {"Authorization": f"Bearer {tok}"}
    missing = await client.post(
        "/api/v1/chat",
        headers=headers,
        json={"message": "hello local", "local_device_id": "missing-node"},
    )
    assert missing.status_code == 404
    started = await client.post(
        "/api/v1/devices/pair/start",
        headers=headers,
        json={"device_name": "lab-pc"},
    )
    assert started.status_code == 200, started.text
    code = started.json()["pairing"]["code"]
    paired = await client.post(
        "/api/v1/devices/pair/complete",
        json={"code": code, "device_name": "lab-pc", "runtime_version": "0.1.0"},
    )
    assert paired.status_code == 200, paired.text
    device_id = paired.json()["device"]["device_id"]
    device_token = paired.json()["device_token"]
    device_headers = {"X-Device-Token": device_token}

    async def serve_one() -> None:
        for _ in range(80):
            claim = await client.post(
                "/api/v1/devices/jobs/claim",
                headers=device_headers,
                json={"load": {"cpu_fraction": 0.1, "available_ram_mb": 16000, "total_ram_mb": 32000}},
            )
            offer = (claim.json() or {}).get("job") or {}
            if offer.get("lease_id"):
                await client.post(
                    f"/api/v1/devices/jobs/lease/{offer['lease_id']}/accept",
                    headers=device_headers,
                )
                await client.post(
                    f"/api/v1/devices/jobs/lease/{offer['lease_id']}/result",
                    headers=device_headers,
                    json={
                        "fencing_token": offer["fencing_token"],
                        "idempotency_key": "local-chat-1",
                        "result": {"content": "local-ok", "tools_executed": False},
                    },
                )
                return
            await asyncio.sleep(0.05)
        raise AssertionError("device never received owner chat job")

    worker = asyncio.create_task(serve_one())
    chat = await client.post(
        "/api/v1/chat",
        headers=headers,
        json={"message": "hello local", "local_device_id": device_id, "local_model": "tiny"},
    )
    await worker
    assert chat.status_code == 200, chat.text
    assert chat.json()["reply"] == "local-ok"
    assert chat.json()["provider"] == f"local:{device_id}"
    reset_gateway_for_tests()
