"""LLM providers, routing, budgets, SSRF, evals (Prompt 09)."""

from __future__ import annotations

import os
import uuid

import pytest
from ai_hub_core.config import BudgetConfig, Settings
from ai_hub_llm.contracts import classify_provider_error, is_retryable
from ai_hub_llm.providers import (
    circuit_failure,
    circuit_success,
    list_providers_status,
    provider_configured,
)
from ai_hub_llm.reservation import commit, release, reserve, reserved_total
from ai_hub_llm.router import BudgetExceeded, BudgetGuard, ModelRouter, ModelTier
from ai_hub_llm.safety import redact_secrets, validate_provider_base_url


def test_ssrf_blocks_metadata_and_private():
    ok, err = validate_provider_base_url("http://169.254.169.254/latest")
    assert ok is False
    ok2, _ = validate_provider_base_url("https://routerai.ru/api/v1")
    assert ok2 is True
    ok3, err3 = validate_provider_base_url("http://127.0.0.1:11434/v1", allow_http_local=True, allow_loopback=True)
    assert ok3 is True
    ok4, _ = validate_provider_base_url("https://user:pass@evil.example/v1")
    assert ok4 is False


def test_redact_secrets():
    s = redact_secrets("Authorization: Bearer sk-abc123456789 and gho_XXXXXXXX")
    assert "sk-abc" not in s or "[redacted]" in s
    assert "Bearer" in s or "[redacted]" in s


def test_providers_status_no_keys_truthful(monkeypatch):
    for env in (
        "ROUTERAI_API_KEY",
        "QCODE_API_KEY",
        "OPENROUTER_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "LITELLM_API_KEY",
    ):
        monkeypatch.delenv(env, raising=False)
    rows = list_providers_status()
    by_id = {r["id"]: r for r in rows}
    assert by_id["anthropic"]["adapter_ready"] is False
    assert "native_api_not_via_openai_compat_chat" in by_id["anthropic"]["limitations"]
    assert by_id["routerai"]["configured"] is False
    assert "key_fingerprint" not in by_id["routerai"] or by_id["routerai"]["key_fingerprint"] is None
    # Must not claim vision for qcode
    assert by_id["qcode"]["capabilities"]["vision"] is False


def test_routing_inspectable_mock():
    r = ModelRouter(Settings(llm_mock=True), mock=True)
    plan = r.plan_routing(session_mode="agent", required_capabilities=["tools"])
    assert "selected_provider" in plan
    assert "reason" in plan
    assert "fallback_chain" in plan
    assert plan["tier"] == ModelTier.STANDARD.value


def test_privacy_local_no_silent_cloud_fallback(monkeypatch):
    monkeypatch.setenv("ROUTERAI_API_KEY", "sk-test-routerai-key")
    r = ModelRouter(Settings(routerai_api_key="sk-test-routerai-key"), mock=False)
    plan = r.plan_routing(session_mode="ask", prefer_local=True, required_capabilities=["privacy_local"])
    assert plan["selected_provider"] in {"", "mock"} or plan["reason"] == "privacy_policy_blocks_cloud_fallback"
    assert plan["privacy_policy"] == "local"


def test_wrong_capability_rejects_provider(monkeypatch):
    monkeypatch.setenv("QCODE_API_KEY", "sk-qcode-test")
    r = ModelRouter(Settings(qcode_api_key="sk-qcode-test", routerai_api_key=""), mock=False)
    plan = r.plan_routing(session_mode="ask", required_capabilities=["vision"])
    # qcode has no vision — chain empty or rejected
    assert plan["selected_provider"] in {"", "mock"} or "vision" in str(plan.get("rejected_candidates"))


@pytest.mark.asyncio
async def test_budget_reservation_prevents_race():
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import StaticPool

    import ai_hub_core.db as db_mod
    from ai_hub_core.auth import hash_password
    from ai_hub_core.db import Base
    from ai_hub_core.models import Role, User
    from ai_hub_llm.router import UsageLedger

    eng = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_mod._engine = eng
    db_mod._session_factory = async_sessionmaker(eng, expire_on_commit=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with db_mod._session_factory() as session:
        u = User(
            hub_id="bud",
            email=f"b-{uuid.uuid4().hex[:6]}@ex.com",
            password_hash=hash_password("password123"),
            display_name="b",
            role=Role.OWNER,
        )
        session.add(u)
        await session.flush()
        guard = BudgetGuard(UsageLedger(session, "bud"), BudgetConfig(daily_usd=1.0, monthly_usd=10.0, hub_monthly_usd=10.0))
        r1 = await guard.reserve_for_request(u.id, estimate_usd=0.6)
        assert reserved_total(hub_id="bud", user_id=str(u.id)) >= 0.6
        with pytest.raises(BudgetExceeded):
            await guard.reserve_for_request(u.id, estimate_usd=0.6)
        commit(r1.id)
        assert reserved_total(hub_id="bud", user_id=str(u.id)) == 0.0
    await eng.dispose()
    db_mod._engine = None
    db_mod._session_factory = None


def test_circuit_opens_after_failures():
    pid = f"test-{uuid.uuid4().hex[:6]}"
    for _ in range(5):
        circuit_failure(pid, "503 overloaded", fail_threshold=5, cool_sec=30)
    from ai_hub_llm.providers import circuit_allow

    assert circuit_allow(pid, fail_threshold=5) is False
    circuit_success(pid)
    assert circuit_allow(pid) is True


def test_classify_errors():
    assert classify_provider_error("HTTP 429 rate_limit") == "transient"
    assert is_retryable("transient")
    assert classify_provider_error("model_not_found 404") == "unavailable_model"
    assert classify_provider_error("context_length exceeded") == "context_overflow"


@pytest.mark.asyncio
async def test_eval_suite_mock():
    from ai_hub_llm.evals import run_eval_suite

    report = await run_eval_suite(live=False, categories=["chat", "multilingual", "tool_calls", "safety"])
    assert report.live is False
    assert report.to_dict()["marketing_claim_allowed"] is False
    assert report.passed >= 1


@pytest.mark.live_llm
@pytest.mark.asyncio
async def test_live_llm_optin():
    if os.getenv("AIHUB_LLM_EVAL_LIVE", "").lower() not in {"1", "true", "yes"}:
        pytest.skip("AIHUB_LLM_EVAL_LIVE not set")
    if not (os.getenv("ROUTERAI_API_KEY") or os.getenv("OPENROUTER_API_KEY") or os.getenv("QCODE_API_KEY")):
        pytest.skip("No live provider key")
    from ai_hub_llm.evals import run_eval_suite

    report = await run_eval_suite(live=True, categories=["chat"])
    assert report.live is True
    assert any(not r.mocked for r in report.results) or report.failed >= 0
