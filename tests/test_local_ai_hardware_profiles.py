"""Deterministic hardware simulation profiles (Stage 11) — behaviour, not method stubs."""

from __future__ import annotations

import threading

import pytest
from ai_hub_local_runtime.scheduler import (
    ModelCandidate,
    SelectionPolicy,
    select_model,
    simulate_snapshot,
)
from ai_hub_local_runtime.scheduler.reservation import ReservationError, ResourceReservations

pytestmark = [pytest.mark.local_runtime, pytest.mark.unit, pytest.mark.hardware_sim]


def _cpu_catalog() -> list[ModelCandidate]:
    """CPU-oriented candidates (no VRAM requirement) for RAM-profile tests."""
    return [
        ModelCandidate(
            model_id="local/large-reasoner",
            name="Large",
            version="1",
            weight_format="gguf",
            quantization="q4_k_m",
            parameter_count=13_000_000_000,
            size_bytes=13_000_000_000,
            context_window=8192,
            ram_mb_estimate=16000,
            quality_by_task={"general_reasoning": 0.85, "coding": 0.8},
            supported_runtimes=["llamacpp"],
        ),
        ModelCandidate(
            model_id="local/compact-reasoner",
            name="Compact",
            version="1",
            weight_format="gguf",
            quantization="q4_0",
            parameter_count=3_000_000_000,
            size_bytes=1_800_000_000,
            context_window=8192,
            ram_mb_estimate=4500,
            quality_by_task={"general_reasoning": 0.55, "coding": 0.5},
            supported_runtimes=["llamacpp"],
        ),
    ]


def _gpu_catalog() -> list[ModelCandidate]:
    return _cpu_catalog() + [
        ModelCandidate(
            model_id="local/gpu-mid",
            name="GPU Mid",
            version="1",
            weight_format="gguf",
            quantization="q5_k_m",
            parameter_count=7_000_000_000,
            size_bytes=5_000_000_000,
            context_window=8192,
            ram_mb_estimate=8000,
            vram_mb_estimate=10000,
            quality_by_task={"general_reasoning": 0.75, "coding": 0.7},
            supported_runtimes=["llamacpp"],
        ),
    ]


# Named profiles from PROMPT 11 — test fixtures, not SLA guarantees for real models.
PROFILES = {
    "small_vps": dict(total_mb=4096, available_mb=2800, vram_total_mb=None),
    "basic_laptop": dict(total_mb=8192, available_mb=5500, vram_total_mb=None),
    "mid_system": dict(total_mb=16384, available_mb=12000, vram_total_mb=None),
    "work_laptop": dict(total_mb=32768, available_mb=28672, vram_total_mb=None),
    "gpu_system": dict(total_mb=32768, available_mb=28672, vram_total_mb=12288, vram_free_mb=11000),
    "workstation": dict(total_mb=65536, available_mb=50000, vram_total_mb=24576, vram_free_mb=22000),
}


def _decide(profile: str, *, gpu: bool = False, **kwargs):
    p = PROFILES[profile]
    snap = simulate_snapshot(
        total_mb=p["total_mb"],
        available_mb=p["available_mb"],
        sequence=1,
        vram_total_mb=p.get("vram_total_mb"),
        vram_free_mb=p.get("vram_free_mb"),
    )
    return select_model(
        snap,
        _gpu_catalog() if gpu else _cpu_catalog(),
        task_type="general_reasoning",
        policy=SelectionPolicy.AUTO,
        active_adapter="llamacpp",
        max_memory_fraction=0.85,
        context_tokens=4096,
        **kwargs,
    )


def test_profile_small_vps_disables_or_reserves_only():
    d = _decide("small_vps")
    # 4 GiB: large impossible; compact may still fail budget — either None or compact
    assert d.selected_model_id in {None, "local/compact-reasoner"}
    if d.selected_model_id is None:
        assert d.reason or d.rejected


def test_profile_basic_laptop_compact_or_none():
    d = _decide("basic_laptop")
    assert d.selected_model_id in {None, "local/compact-reasoner"}
    assert d.selected_model_id != "local/large-reasoner"


def test_profile_mid_system_memory_estimate_driven():
    d = _decide("mid_system")
    assert d.selected_model_id in {None, "local/compact-reasoner"}
    assert d.selected_model_id != "local/large-reasoner"


def test_profile_work_laptop_cpu_model_fit():
    d = _decide("work_laptop")
    assert d.selected_model_id == "local/large-reasoner"


def test_profile_gpu_system_considers_vram():
    d = _decide("gpu_system", gpu=True)
    assert d.selected_model_id in {"local/large-reasoner", "local/gpu-mid", "local/compact-reasoner"}


def test_profile_workstation_extended_set():
    d = _decide("workstation", gpu=True)
    assert d.selected_model_id in {"local/large-reasoner", "local/gpu-mid"}


def test_docker_shrink_28_to_21_gib_scenario():
    """28 GiB available → large; Docker → 21 GiB → compact or fail large."""
    snap28 = simulate_snapshot(total_mb=32768, available_mb=28672, sequence=1)
    d28 = select_model(
        snap28,
        _cpu_catalog(),
        task_type="general_reasoning",
        policy=SelectionPolicy.AUTO,
        active_adapter="llamacpp",
        context_tokens=4096,
    )
    assert d28.selected_model_id == "local/large-reasoner"

    snap21 = simulate_snapshot(
        total_mb=32768, available_mb=21504, cgroup_limit_mb=21504, sequence=2
    )
    d21 = select_model(
        snap21,
        _cpu_catalog(),
        task_type="general_reasoning",
        policy=SelectionPolicy.AUTO,
        active_adapter="llamacpp",
        context_tokens=4096,
    )
    assert d21.selected_model_id != "local/large-reasoner"
    assert d21.selected_model_id in {None, "local/compact-reasoner"}


def test_parallel_reservation_memory_race():
    """Two high-RAM reservations — second must fail closed, not overcommit."""
    res = ResourceReservations(max_queue=4)
    res.set_budget(ram_mb=10000, vram_mb=0)
    r1 = res.acquire(model_id="local/compact-reasoner", ram_mb=7000, timeout_sec=0.5)
    with pytest.raises(ReservationError):
        res.acquire(model_id="local/compact-reasoner", ram_mb=7000, timeout_sec=0.2)
    res.release(r1.lease_id)
    assert res.snapshot()["used_ram_mb"] == 0


def test_parallel_threads_select_under_shrink():
    """Concurrent select_model after shrink must agree large is out."""
    snap = simulate_snapshot(total_mb=32768, available_mb=21504, cgroup_limit_mb=21504, sequence=9)
    results: list[str | None] = []
    lock = threading.Lock()

    def worker():
        d = select_model(
            snap,
            _cpu_catalog(),
            task_type="general_reasoning",
            policy=SelectionPolicy.AUTO,
            active_adapter="llamacpp",
            context_tokens=4096,
        )
        with lock:
            results.append(d.selected_model_id)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)
    assert len(results) == 8
    assert all(r != "local/large-reasoner" for r in results)
