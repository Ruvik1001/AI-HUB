"""AI Task Router — local vs cloud without trusting LLM complexity alone (Stage 7)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from ai_hub_llm.contracts import RoutingDecision
from ai_hub_llm.inference.profiles import profile_requirements
from ai_hub_llm.inference.task_requirements import (
    AllowedLocation,
    CostPreference,
    FallbackPolicy,
    LatencyPreference,
    PrivacyClass,
    TaskRequirements,
)
from ai_hub_llm.privacy_policies import (
    InferencePrivacyPolicy,
    PrivacyContext,
    cloud_inference_allowed,
    prefer_cloud_executor,
    prefer_local_executor,
    resolve_privacy_policy,
)
from ai_hub_llm.providers import executor_for_provider


@dataclass
class RouteSignals:
    """Measured / catalog signals — never sole LLM opinion."""

    input_chars: int = 0
    context_tokens: int = 0
    local_available: bool = False
    local_quality: float | None = None  # 0..1 from Evaluation Engine aggregate
    cloud_available: bool = True
    device_available: bool = False
    estimated_local_latency_ms: float | None = None
    estimated_cloud_latency_ms: float | None = None
    estimated_local_cost_usd: float = 0.0
    estimated_cloud_cost_usd: float = 0.0
    required_capabilities: list[str] = field(default_factory=list)
    # Optional AI hint — advisory only; never sole authority
    ai_complexity_hint: str | None = None  # low | medium | high
    eval_scores: dict[str, float] = field(default_factory=dict)  # category -> score


@dataclass
class RoutePlan:
    executor: str  # cloud | colocated_local | device | mock | ""
    privacy: PrivacyContext
    requirements: TaskRequirements
    decision: RoutingDecision
    score_breakdown: dict[str, float] = field(default_factory=dict)
    rule_hits: list[str] = field(default_factory=list)
    ai_hint_used: bool = False
    ai_hint_weight: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "executor": self.executor,
            "privacy": self.privacy.to_dict(),
            "requirements": self.requirements.to_dict(),
            "decision": self.decision.to_dict(),
            "score_breakdown": self.score_breakdown,
            "rule_hits": list(self.rule_hits),
            "ai_hint_used": self.ai_hint_used,
            "ai_hint_weight": self.ai_hint_weight,
        }


def _complexity_from_signals(signals: RouteSignals, req: TaskRequirements) -> str:
    """Deterministic complexity — not from another LLM."""
    score = 0
    if signals.context_tokens >= 16_000 or signals.input_chars >= 40_000:
        score += 2
    elif signals.context_tokens >= 4_000 or signals.input_chars >= 8_000:
        score += 1
    if req.minimum_quality_profile == "high":
        score += 2
    elif req.minimum_quality_profile == "standard":
        score += 1
    caps = set(c.lower() for c in (signals.required_capabilities or req.required_capabilities))
    if "tools" in caps or "reasoning" in caps:
        score += 1
    if "vision" in caps:
        score += 1
    if score >= 4:
        return "high"
    if score >= 2:
        return "medium"
    return "low"


class TaskRouter:
    """
    Extends ModelRouter planning — does not replace it (ADR-002).
    Combines: task profiles, deterministic rules, eval scores, measured costs/latency,
    privacy, and an optional low-weight AI hint.
    """

    AI_HINT_MAX_WEIGHT = 0.15  # never dominate

    def __init__(self, model_router: Any | None = None) -> None:
        self.model_router = model_router

    def route(
        self,
        *,
        task_type: str | None = None,
        profile_id: str | None = None,
        requirements: TaskRequirements | None = None,
        signals: RouteSignals | None = None,
        privacy_policy: InferencePrivacyPolicy | str = InferencePrivacyPolicy.CLOUD_PREFERRED,
        project_policy: InferencePrivacyPolicy | str | None = None,
        task_policy: InferencePrivacyPolicy | str | None = None,
        allow_cloud_fallback: bool = False,
        session_mode: str = "ask",
        tier: str | None = None,
    ) -> RoutePlan:
        signals = signals or RouteSignals()
        if requirements is None:
            if profile_id:
                requirements = profile_requirements(profile_id)
            else:
                requirements = TaskRequirements(task_type=task_type or "general_reasoning")
                if task_type:
                    try:
                        requirements = profile_requirements(task_type)
                    except Exception:  # noqa: BLE001
                        pass

        privacy = resolve_privacy_policy(
            requested=privacy_policy,
            project_policy=project_policy,
            task_policy=task_policy,
            data_classification=requirements.privacy_classification,
            allow_cloud_fallback=allow_cloud_fallback,
        )
        # Align TaskRequirements fallback with privacy
        if privacy.policy == InferencePrivacyPolicy.LOCAL_ONLY:
            requirements.fallback_policy = FallbackPolicy.LOCAL_ONLY
            if AllowedLocation.CLOUD in requirements.allowed_execution_locations:
                requirements.allowed_execution_locations = [
                    x
                    for x in requirements.allowed_execution_locations
                    if x != AllowedLocation.CLOUD
                ] or [AllowedLocation.DEVICE, AllowedLocation.COLOCATED_LOCAL]

        rules: list[str] = []
        scores: dict[str, float] = {}

        complexity = _complexity_from_signals(signals, requirements)
        rules.append(f"complexity={complexity}")

        # Base preference from privacy + cost/latency
        local_score = 0.0
        cloud_score = 0.0

        if prefer_local_executor(privacy):
            local_score += 3.0
            rules.append("privacy_prefers_local")
        if prefer_cloud_executor(privacy):
            cloud_score += 3.0
            rules.append("privacy_prefers_cloud")
        if privacy.policy == InferencePrivacyPolicy.LOCAL_ONLY:
            cloud_score = -100.0
            rules.append("local_only_hard")
        if privacy.policy == InferencePrivacyPolicy.CLOUD_ONLY:
            local_score = -100.0
            rules.append("cloud_only_hard")
        if not cloud_inference_allowed(privacy):
            cloud_score = -100.0
            rules.append("cloud_inference_blocked")

        if signals.local_available:
            local_score += 1.5
            rules.append("local_available")
        else:
            local_score -= 2.0
            rules.append("local_unavailable")
        if signals.device_available:
            local_score += 0.5
        if not signals.cloud_available:
            cloud_score -= 2.0
            rules.append("cloud_unavailable")

        # Eval quality (aggregate, not single test)
        lq = signals.local_quality
        if lq is None and signals.eval_scores:
            vals = list(signals.eval_scores.values())
            lq = sum(vals) / len(vals) if vals else None
        if lq is not None:
            local_score += float(lq) * 2.0
            scores["local_eval"] = float(lq)
            rules.append(f"local_eval={lq:.2f}")

        # Cost preference
        if requirements.cost_preference == CostPreference.MINIMIZE:
            if signals.estimated_local_cost_usd <= signals.estimated_cloud_cost_usd:
                local_score += 1.0
                rules.append("cost_favors_local")
            else:
                cloud_score += 0.5
        if requirements.latency_preference == LatencyPreference.LOW:
            if (signals.estimated_local_latency_ms or 9e9) < (
                signals.estimated_cloud_latency_ms or 9e9
            ):
                local_score += 0.8
                rules.append("latency_favors_local")

        # Large context may need cloud strong models unless local quality high
        if complexity == "high" and (lq is None or lq < 0.55):
            cloud_score += 1.0
            rules.append("high_complexity_cloud_bias")

        # Optional AI hint — capped weight
        ai_used = False
        ai_w = 0.0
        hint = (signals.ai_complexity_hint or "").lower().strip()
        if hint in {"low", "medium", "high"}:
            ai_used = True
            ai_w = self.AI_HINT_MAX_WEIGHT
            # If AI disagrees with deterministic complexity, still only nudge
            if hint == "high":
                cloud_score += ai_w
            elif hint == "low":
                local_score += ai_w
            rules.append(f"ai_hint={hint}_w={ai_w}")
            # If AI says high but deterministic says low, do not flip solely on AI
            if hint == "high" and complexity == "low":
                cloud_score -= ai_w * 0.5
                rules.append("ai_hint_discounted_vs_rules")

        scores["local"] = local_score
        scores["cloud"] = cloud_score

        # Choose executor family
        if privacy.policy == InferencePrivacyPolicy.CLOUD_ONLY:
            executor = "cloud" if signals.cloud_available else ""
        elif privacy.policy == InferencePrivacyPolicy.LOCAL_ONLY:
            if signals.device_available:
                executor = "device"
            elif signals.local_available:
                executor = "colocated_local"
            else:
                executor = ""
        elif local_score >= cloud_score:
            if signals.device_available:
                executor = "device"
            elif signals.local_available:
                executor = "colocated_local"
            elif cloud_inference_allowed(privacy) and signals.cloud_available:
                executor = "cloud"
                rules.append("fallback_to_cloud_allowed")
            else:
                executor = ""
        else:
            if signals.cloud_available and cloud_inference_allowed(privacy):
                executor = "cloud"
            elif signals.local_available or signals.device_available:
                executor = "device" if signals.device_available else "colocated_local"
                rules.append("cloud_down_use_local")
            else:
                executor = ""

        # Build / enrich RoutingDecision via ModelRouter when present
        prefer_local = prefer_local_executor(privacy) or executor in {
            "device",
            "colocated_local",
        }
        req_caps = list(
            dict.fromkeys(
                list(requirements.required_capabilities)
                + list(signals.required_capabilities)
            )
        )
        if self.model_router is not None:
            raw = self.model_router.plan_routing(
                session_mode=session_mode,
                tier=tier,
                required_capabilities=req_caps or None,
                estimated_prompt_tokens=max(1, signals.context_tokens or signals.input_chars // 4),
                prefer_local=prefer_local
                and privacy.policy
                in {
                    InferencePrivacyPolicy.LOCAL_ONLY,
                    InferencePrivacyPolicy.LOCAL_PREFERRED,
                },
            )
            fields = RoutingDecision.__dataclass_fields__
            decision = RoutingDecision(
                **{k: raw[k] for k in fields if k in raw}  # type: ignore[arg-type]
            )
            decision.privacy_policy = privacy.policy.value
            if executor:
                decision.executor = executor
            elif decision.selected_provider:
                decision.executor = executor_for_provider(decision.selected_provider)
        else:
            decision = RoutingDecision(
                selected_provider="",
                selected_model="",
                tier=tier or "standard",
                reason=";".join(rules[:8]),
                required_capabilities=req_caps,
                estimated_cost_usd=signals.estimated_cloud_cost_usd
                if executor == "cloud"
                else signals.estimated_local_cost_usd,
                fallback_chain=[],
                privacy_policy=privacy.policy.value,
                executor=executor,
            )

        if not executor and privacy.policy == InferencePrivacyPolicy.LOCAL_ONLY:
            decision.reason = "local_only_no_local_capacity"
            decision.selected_provider = ""
            decision.selected_model = ""

        return RoutePlan(
            executor=executor,
            privacy=privacy,
            requirements=requirements,
            decision=decision,
            score_breakdown=scores,
            rule_hits=rules,
            ai_hint_used=ai_used,
            ai_hint_weight=ai_w,
        )
