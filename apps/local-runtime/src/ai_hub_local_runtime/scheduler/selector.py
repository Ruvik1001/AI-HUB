"""Adaptive model selection from Resource Snapshot + Memory Estimator + policy."""

from __future__ import annotations

from ai_hub_local_runtime.profiler.budget import compute_fit_budget
from ai_hub_local_runtime.profiler.types import ResourceSnapshot
from ai_hub_local_runtime.scheduler.memory_estimator import MemoryEstimator
from ai_hub_local_runtime.scheduler.policies import (
    cloud_fallback_allowed,
    local_selection_enabled,
    prefer_economy,
    prefer_quality,
)
from ai_hub_local_runtime.scheduler.types import (
    ModelCandidate,
    SelectionDecision,
    SelectionPolicy,
)


def select_model(
    snapshot: ResourceSnapshot,
    candidates: list[ModelCandidate],
    *,
    task_type: str,
    policy: SelectionPolicy | str = SelectionPolicy.AUTO,
    context_tokens: int = 4096,
    estimator: MemoryEstimator | None = None,
    active_adapter: str = "llamacpp",
    manual_model_id: str | None = None,
    previous_model_id: str | None = None,
    hysteresis_ram_mb: int = 1024,
    max_memory_fraction: float = 0.70,
    reserved_ram_mb: int = 0,
    runtime: str = "llamacpp",
    required_capabilities: list[str] | None = None,
) -> SelectionDecision:
    """
    Pick best safe local model. Not by parameter count alone — quality_by_task + fit.
    Hysteresis: keep previous if it still fits and new winner's advantage is tiny.
    """
    pol = policy if isinstance(policy, SelectionPolicy) else SelectionPolicy(str(policy))
    est = estimator or MemoryEstimator()
    rejected: list[dict[str, str]] = []

    if not local_selection_enabled(pol):
        return SelectionDecision(
            selected_model_id=None,
            policy=pol.value,
            task_type=task_type,
            estimate=None,
            usable_ram_mb=0,
            usable_vram_mb=None,
            reason="cloud_only_policy",
            cloud_fallback_allowed=True,
            cloud_fallback_suggested=True,
            snapshot_sequence=snapshot.sequence,
        )

    if pol == SelectionPolicy.MANUAL:
        if not manual_model_id:
            return SelectionDecision(
                selected_model_id=None,
                policy=pol.value,
                task_type=task_type,
                estimate=None,
                usable_ram_mb=0,
                usable_vram_mb=None,
                reason="manual_model_required",
                cloud_fallback_allowed=False,
                snapshot_sequence=snapshot.sequence,
            )
        candidates = [c for c in candidates if c.model_id == manual_model_id]

    # Cap usable memory by user fraction of available
    avail = snapshot.memory.available_mb
    if avail is None:
        return SelectionDecision(
            selected_model_id=None,
            policy=pol.value,
            task_type=task_type,
            estimate=None,
            usable_ram_mb=0,
            usable_vram_mb=None,
            reason="available_ram_unknown",
            cloud_fallback_allowed=cloud_fallback_allowed(pol),
            cloud_fallback_suggested=cloud_fallback_allowed(pol),
            snapshot_sequence=snapshot.sequence,
        )

    fraction = max(0.1, min(0.95, float(max_memory_fraction)))
    # Pool budget for Local AI after profiler deductions for a probe requirement
    probe = compute_fit_budget(
        snapshot,
        required_ram_mb=1,
        context_tokens=0,
        active_tasks_mb=reserved_ram_mb,
    )
    usable_cap = min(probe.usable_ram_mb, int(avail * fraction))
    usable_vram = probe.usable_vram_mb

    req_caps = {str(x).lower() for x in (required_capabilities or [])}
    scored: list[tuple[float, ModelCandidate, object]] = []

    for c in candidates:
        if c.supported_runtimes and active_adapter not in [
            x.lower().replace(".", "").replace("-", "") for x in c.supported_runtimes
        ] and active_adapter not in [x.lower() for x in c.supported_runtimes]:
            # Soft check — allow if runtime list empty
            if c.supported_runtimes:
                # normalize llamacpp vs llama.cpp
                norms = {_norm_rt(x) for x in c.supported_runtimes}
                if _norm_rt(active_adapter) not in norms:
                    rejected.append({"model_id": c.model_id, "reason": "runtime_mismatch"})
                    continue

        for cap in req_caps:
            if cap in c.capabilities and not c.capabilities[cap]:
                rejected.append({"model_id": c.model_id, "reason": f"missing_cap:{cap}"})
                break
        else:
            estimate = est.estimate(
                c,
                context_tokens=context_tokens,
                runtime=runtime or active_adapter,
            )
            need = estimate.total_ram_mb
            if need > usable_cap:
                rejected.append(
                    {
                        "model_id": c.model_id,
                        "reason": f"ram_budget need={need} usable={usable_cap}",
                    }
                )
                continue
            if estimate.total_vram_mb > 0 and usable_vram is not None and estimate.total_vram_mb > usable_vram:
                rejected.append(
                    {
                        "model_id": c.model_id,
                        "reason": f"vram_budget need={estimate.total_vram_mb} usable={usable_vram}",
                    }
                )
                continue

            quality = float(c.quality_by_task.get(task_type, c.quality_by_task.get("general_reasoning", 0.3)))
            # Score: quality primary; economy prefers smaller footprint; never param-count alone
            if prefer_economy(pol):
                score = quality * 0.4 + (1.0 - min(1.0, need / max(1, usable_cap))) * 0.6
            elif prefer_quality(pol):
                score = quality * 0.75 + (1.0 - min(1.0, need / max(1, usable_cap))) * 0.25
            else:
                score = quality * 0.6 + (1.0 - min(1.0, need / max(1, usable_cap))) * 0.4
            # Slight preference for already-resident model (caller may boost via previous)
            if previous_model_id and c.model_id == previous_model_id:
                score += 0.02
            scored.append((score, c, estimate))

    if not scored:
        allow = cloud_fallback_allowed(pol)
        return SelectionDecision(
            selected_model_id=None,
            policy=pol.value,
            task_type=task_type,
            estimate=None,
            usable_ram_mb=usable_cap,
            usable_vram_mb=usable_vram,
            rejected=rejected,
            reason="no_safe_local_model",
            cloud_fallback_allowed=allow,
            cloud_fallback_suggested=allow,
            snapshot_sequence=snapshot.sequence,
        )

    scored.sort(key=lambda t: t[0], reverse=True)
    best_score, best, best_est = scored[0]

    # Hysteresis: keep previous if still eligible and within margin
    hysteresis_kept = False
    if previous_model_id and previous_model_id != best.model_id:
        for score, c, estimate in scored:
            if c.model_id != previous_model_id:
                continue
            # Keep if previous still fits and score gap small OR RAM headroom change < hysteresis
            if best_score - score <= 0.05:
                best, best_est = c, estimate
                hysteresis_kept = True
            elif estimate.total_ram_mb + hysteresis_ram_mb >= best_est.total_ram_mb:
                # Oscillation guard: don't switch for small RAM preference
                if abs(estimate.total_ram_mb - best_est.total_ram_mb) < hysteresis_ram_mb:
                    best, best_est = c, estimate
                    hysteresis_kept = True
            break

    return SelectionDecision(
        selected_model_id=best.model_id,
        policy=pol.value,
        task_type=task_type,
        estimate=best_est,  # type: ignore[arg-type]
        usable_ram_mb=usable_cap,
        usable_vram_mb=usable_vram,
        rejected=rejected,
        reason="selected",
        cloud_fallback_allowed=cloud_fallback_allowed(pol),
        cloud_fallback_suggested=False,
        snapshot_sequence=snapshot.sequence,
        hysteresis_kept_previous=hysteresis_kept,
    )


def _norm_rt(name: str) -> str:
    return name.lower().replace(".", "").replace("-", "").replace("_", "")
