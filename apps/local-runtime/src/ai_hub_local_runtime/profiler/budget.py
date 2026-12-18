"""Conservative usable-memory budget — never treat all available RAM as model-eligible."""

from __future__ import annotations

from ai_hub_local_runtime.profiler.types import (
    BudgetDeduction,
    ModelFitBudget,
    ResourceSnapshot,
)


def estimate_context_kv_mb(*, context_tokens: int, bytes_per_token: float = 32.0) -> int:
    """Rough KV-cache estimate; callers pass measured coeffs when known.

    Non-zero context always reserves at least 1 MiB (avoid silent 0 from int truncation).
    """
    if context_tokens <= 0:
        return 0
    raw = int((context_tokens * bytes_per_token) / (1024 * 1024))
    return max(1, raw)


def compute_fit_budget(
    snapshot: ResourceSnapshot,
    *,
    required_ram_mb: int,
    required_vram_mb: int = 0,
    context_tokens: int = 0,
    active_tasks_mb: int = 0,
    system_reserve_mb: int | None = None,
    inference_reserve_mb: int = 1024,
    runtime_overhead_mb: int = 512,
    ide_os_headroom_mb: int = 2048,
    prefer_gpu_index: int = 0,
) -> ModelFitBudget:
    """
    usable = available
      - system_reserve
      - active_tasks
      - inference_reserve
      - context_kv_estimate
      - runtime_overhead
      - ide_os_headroom

    Missing available → conservative, usable=0, fit=False.
    """
    mem = snapshot.memory
    available = mem.available_mb
    conservative = snapshot.conservative or available is None
    deductions: list[BudgetDeduction] = []

    if available is None:
        return ModelFitBudget(
            available_ram_mb=None,
            usable_ram_mb=0,
            usable_vram_mb=_usable_vram(snapshot, prefer_gpu_index),
            deductions=[
                BudgetDeduction(
                    "unavailable",
                    0,
                    "available_ram_unknown_conservative_refuse",
                )
            ],
            required_ram_mb=required_ram_mb,
            required_vram_mb=required_vram_mb,
            fit_ram=False,
            fit_vram=required_vram_mb <= 0,
            fit=False,
            conservative=True,
            reason="available_ram_unknown",
            snapshot_sequence=snapshot.sequence,
        )

    total = mem.total_mb or available
    if system_reserve_mb is None:
        # max(2 GiB, 10% of physical) — higher if pressure warn/critical
        base = max(2048, int(0.10 * total))
        if mem.pressure == "critical":
            base = max(base, int(0.25 * total))
            conservative = True
        elif mem.pressure == "warn":
            base = max(base, int(0.15 * total))
        elif mem.pressure == "unknown":
            base = max(base, int(0.15 * total))
            conservative = True
        system_reserve_mb = base

    ctx_mb = estimate_context_kv_mb(context_tokens=context_tokens)
    # Always record deduction lines (including 0) for auditability of the formula
    for name, mb, reason in (
        ("system_reserve", system_reserve_mb, "os_and_system_reserve"),
        ("active_tasks", max(0, active_tasks_mb), "resident_inference_tasks"),
        ("inference_reserve", inference_reserve_mb, "engine_scratch_and_peak"),
        ("context_kv", ctx_mb, "kv_cache_estimate"),
        ("runtime_overhead", runtime_overhead_mb, "local_runtime_process"),
        ("ide_os_headroom", ide_os_headroom_mb, "ide_and_os_stability"),
    ):
        deductions.append(BudgetDeduction(name, int(mb), reason))

    deducted = sum(d.mb for d in deductions)
    usable = max(0, int(available) - deducted)
    usable_vram = _usable_vram(snapshot, prefer_gpu_index)

    # Unified memory (Apple): VRAM fit uses usable RAM, not a separate pool
    unified = any(g.unified_memory for g in snapshot.gpus)
    if unified and required_vram_mb > 0:
        fit_vram = usable >= required_vram_mb
        vram_note_usable = usable
    elif required_vram_mb <= 0:
        fit_vram = True
        vram_note_usable = usable_vram
    elif usable_vram is None:
        fit_vram = False
        conservative = True
        vram_note_usable = None
    else:
        fit_vram = usable_vram >= required_vram_mb
        vram_note_usable = usable_vram

    fit_ram = usable >= required_ram_mb
    fit = fit_ram and fit_vram
    if not fit_ram:
        reason = f"ram_shortfall usable={usable} required={required_ram_mb}"
    elif not fit_vram:
        reason = f"vram_shortfall usable={vram_note_usable} required={required_vram_mb}"
    else:
        reason = "ok"

    return ModelFitBudget(
        available_ram_mb=available,
        usable_ram_mb=usable,
        usable_vram_mb=vram_note_usable if not unified else usable,
        deductions=deductions,
        required_ram_mb=required_ram_mb,
        required_vram_mb=required_vram_mb,
        fit_ram=fit_ram,
        fit_vram=fit_vram,
        fit=fit,
        conservative=conservative,
        reason=reason,
        snapshot_sequence=snapshot.sequence,
    )


def _usable_vram(snapshot: ResourceSnapshot, index: int) -> int | None:
    if not snapshot.gpus:
        return None
    for g in snapshot.gpus:
        if g.index == index:
            if g.unified_memory:
                return snapshot.memory.available_mb
            if g.vram_free_mb is not None:
                # Leave 10% VRAM headroom when known
                return max(0, int(g.vram_free_mb * 0.90))
            return None
    g0 = snapshot.gpus[0]
    if g0.unified_memory:
        return snapshot.memory.available_mb
    if g0.vram_free_mb is not None:
        return max(0, int(g0.vram_free_mb * 0.90))
    return None
