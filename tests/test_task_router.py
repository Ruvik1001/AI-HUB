"""Stage 7: Task Router, privacy, fallback, side effects, cost, evaluation."""

from __future__ import annotations

import pytest
from ai_hub_core.config import Settings
from ai_hub_llm.cost_optimizer import CostOptimizer
from ai_hub_llm.evaluation import ModelEvaluationEngine
from ai_hub_llm.fallback import FallbackOrchestrator, FallbackReason
from ai_hub_llm.inference.task_requirements import PrivacyClass
from ai_hub_llm.privacy_policies import (
    InferencePrivacyPolicy,
    SafeLogFields,
    cloud_inference_allowed,
    resolve_privacy_policy,
)
from ai_hub_llm.router import ModelRouter
from ai_hub_llm.side_effects import SideEffectGuard, idempotency_key_for, is_external_side_effect
from ai_hub_llm.task_router import RouteSignals, TaskRouter


def test_local_only_never_clouds():
    ctx = resolve_privacy_policy(requested=InferencePrivacyPolicy.LOCAL_ONLY)
    assert cloud_inference_allowed(ctx) is False


def test_restricted_forces_local_even_cloud_preferred():
    ctx = resolve_privacy_policy(
        requested=InferencePrivacyPolicy.CLOUD_PREFERRED,
        data_classification=PrivacyClass.RESTRICTED,
        allow_cloud_fallback=True,
    )
    assert ctx.policy == InferencePrivacyPolicy.LOCAL_ONLY
    assert cloud_inference_allowed(ctx) is False


def test_local_preferred_fallback_requires_explicit_grant():
    blocked = resolve_privacy_policy(requested=InferencePrivacyPolicy.LOCAL_PREFERRED)
    assert cloud_inference_allowed(blocked) is False
    allowed = resolve_privacy_policy(
        requested=InferencePrivacyPolicy.LOCAL_PREFERRED,
        allow_cloud_fallback=True,
    )
    assert cloud_inference_allowed(allowed) is True


def test_per_task_and_per_project_resolution():
    ctx = resolve_privacy_policy(
        requested=InferencePrivacyPolicy.PER_TASK,
        task_policy=InferencePrivacyPolicy.CLOUD_ONLY,
    )
    assert ctx.policy == InferencePrivacyPolicy.CLOUD_ONLY
    ctx2 = resolve_privacy_policy(
        requested=InferencePrivacyPolicy.PER_PROJECT,
        project_policy=InferencePrivacyPolicy.LOCAL_ONLY,
    )
    assert ctx2.policy == InferencePrivacyPolicy.LOCAL_ONLY


def test_safe_log_fields_omit_secrets():
    d = SafeLogFields(
        request_id="r1",
        policy="local_only",
        extra={"prompt": "SECRET", "token": "x", "attempt_note": "ok"},
    ).to_dict()
    assert "prompt" not in d
    assert "token" not in d
    assert d["attempt_note"] == "ok"


def test_task_router_local_success():
    r = ModelRouter(Settings(llm_mock=True), mock=True)
    tr = TaskRouter(r)
    plan = tr.route(
        task_type="coding",
        privacy_policy=InferencePrivacyPolicy.LOCAL_PREFERRED,
        signals=RouteSignals(
            local_available=True,
            local_quality=0.8,
            cloud_available=True,
            input_chars=100,
            context_tokens=500,
            eval_scores={"coding": 0.85, "reasoning": 0.7},
        ),
    )
    assert plan.executor in {"colocated_local", "device"}
    assert plan.privacy.policy == InferencePrivacyPolicy.LOCAL_PREFERRED
    assert plan.ai_hint_weight <= TaskRouter.AI_HINT_MAX_WEIGHT


def test_task_router_ai_hint_not_sole_authority():
    tr = TaskRouter(None)
    plan = tr.route(
        task_type="classification",
        privacy_policy=InferencePrivacyPolicy.LOCAL_PREFERRED,
        signals=RouteSignals(
            local_available=True,
            local_quality=0.9,
            cloud_available=True,
            input_chars=50,
            context_tokens=100,
            ai_complexity_hint="high",  # would push cloud, but local quality + privacy win
        ),
    )
    assert plan.ai_hint_used is True
    assert plan.executor in {"colocated_local", "device"}
    assert any("ai_hint_discounted" in h or "ai_hint=" in h for h in plan.rule_hits)


def test_task_router_local_only_no_capacity():
    tr = TaskRouter(None)
    plan = tr.route(
        privacy_policy=InferencePrivacyPolicy.LOCAL_ONLY,
        signals=RouteSignals(local_available=False, cloud_available=True),
    )
    assert plan.executor == ""
    assert plan.decision.reason == "local_only_no_local_capacity"


def test_fallback_chain_exhaustion_and_no_cycle():
    orch = FallbackOrchestrator(
        [("a", "m1", "cloud"), ("b", "m2", "cloud"), ("a", "m1", "cloud")],
        max_attempts=5,
        max_per_provider=2,
    )
    seen = []
    while True:
        c = orch.next_candidate()
        if c is None:
            break
        seen.append(c[0])
        orch.record(
            provider=c[0],
            model=c[1],
            executor=c[2],
            reason=FallbackReason.PROVIDER_UNAVAILABLE,
            ok=False,
        )
    assert "a" in seen and "b" in seen
    assert orch.trace.exhausted or orch.is_exhausted()
    # Cycle on duplicate (a,m1) blocked
    assert orch.trace.cycle_blocked is True


@pytest.mark.asyncio
async def test_side_effect_not_replayed_on_retry():
    calls: list[str] = []

    async def exec_tool(name: str, args: dict):
        calls.append(name)
        return {"ok": True, "paid": True}

    guard = SideEffectGuard(scope="job-1")
    wrapped = guard.wrap_tool_executor(exec_tool)
    r1 = await wrapped("send_payment", {"amount": 10})  # type: ignore[misc]
    r2 = await wrapped("send_payment", {"amount": 10})  # type: ignore[misc]
    assert calls == ["send_payment"]
    assert r1.get("ok") is True
    assert r2.get("idempotent_replay") is True
    assert r2.get("skipped") is True
    assert len(guard.skipped_replays) == 1


def test_idempotency_key_stable_and_external_detect():
    k1 = idempotency_key_for(phase="external", name="create_pr", payload={"repo": "x"})
    k2 = idempotency_key_for(phase="external", name="create_pr", payload={"repo": "x"})
    assert k1 == k2
    assert is_external_side_effect("create_pr")
    assert not is_external_side_effect("local_read")


def test_cost_optimizer_estimated_vs_confirmed():
    opt = CostOptimizer()
    opt.record(
        estimated_cost_usd=0.02,
        confirmed_cost_usd=0.018,
        usage_missing=False,
        prompt_tokens=1000,
        completion_tokens=500,
        project_id="p1",
        user_id="u1",
        agent_id="coder",
        task_type="coding",
        model="m",
        provider="routerai",
        executor="cloud",
    )
    opt.record(
        estimated_cost_usd=0.0,
        prompt_tokens=1000,
        completion_tokens=500,
        project_id="p1",
        executor="device",
        provider="device",
        model="local/x",
    )
    agg = opt.analytics(project_id="p1")
    assert agg.events == 2
    assert agg.confirmed_spend_usd >= 0.0
    assert agg.estimated_savings_usd >= agg.confirmed_savings_usd or agg.confirmed_savings_usd >= 0
    assert "p1" in agg.by_project
    assert "coding" in agg.by_task_type or "_" in agg.by_task_type


@pytest.mark.asyncio
async def test_evaluation_engine_v2_and_no_single_test_pick(tmp_path):
    eng = ModelEvaluationEngine(tmp_path / "evals.json")
    run = await eng.run(model_id="fixture-a", provider="mock", dataset_version="v2", live=False)
    assert run.dataset_version == "v2"
    assert run.report["passed"] >= 1
    assert run.report["marketing_claim_allowed"] is False
    sc = eng.scorecard("fixture-a")
    assert sc is not None
    assert sc.cases_total >= 3
    # prefer_model requires multi-category evidence
    assert eng.prefer_model(["fixture-a"], min_categories=2) == "fixture-a"
    assert eng.prefer_model(["unknown"], min_categories=3) is None


@pytest.mark.asyncio
async def test_chat_local_only_mock_and_privacy():
    r = ModelRouter(Settings(llm_mock=True), mock=True)
    result = await r.chat(
        messages=[{"role": "user", "content": "hi"}],
        privacy_policy="local_only",
        data_classification="restricted",
    )
    assert result.mocked is True
    assert result.routing is not None
    assert result.routing.get("privacy_policy") == "local_only"


@pytest.mark.asyncio
async def test_invalid_structured_output_triggers_fallback_reason():
    # Mock path does not hit schema validation on provider loop; unit-test orchestrator mapping
    from ai_hub_llm.fallback import map_error_to_fallback_reason

    assert map_error_to_fallback_reason("provider_error", "invalid_json_schema") == FallbackReason.INVALID_JSON_SCHEMA
    assert map_error_to_fallback_reason("timeout", "hang") == FallbackReason.MODEL_HANG


@pytest.mark.asyncio
async def test_duplicate_side_effect_across_inference_attempts():
    guard = SideEffectGuard(scope="dup")
    n = {"c": 0}

    async def pay(name, args):
        n["c"] += 1
        return {"ok": True}

    w = guard.wrap_tool_executor(pay)
    guard.begin_inference_attempt()
    await w("send_payment", {"id": 1})  # type: ignore[misc]
    guard.begin_inference_attempt()
    out = await w("send_payment", {"id": 1})  # type: ignore[misc]
    assert n["c"] == 1
    assert out["skipped"] is True
    cp = guard.checkpoint_patch()
    assert cp["resume_safe"] is True
    assert cp["side_effect_pending"] is False
