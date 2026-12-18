"""Adaptive Resource Scheduler — central Local AI selection + reservation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ai_hub_local_runtime.profiler.profiler import HardwareProfiler
from ai_hub_local_runtime.profiler.types import MemoryInfo, ResourceSnapshot
from ai_hub_local_runtime.registry.types import CatalogEntry, InstalledModel
from ai_hub_local_runtime.residency import ResidencyManager
from ai_hub_local_runtime.scheduler.memory_estimator import MemoryEstimator
from ai_hub_local_runtime.scheduler.reservation import ResourceReservations
from ai_hub_local_runtime.scheduler.selector import select_model
from ai_hub_local_runtime.scheduler.types import (
    ModelCandidate,
    SelectionDecision,
    SelectionPolicy,
    TaskPriority,
)


class AdaptiveScheduler:
    def __init__(
        self,
        profiler: HardwareProfiler,
        residency: ResidencyManager,
        *,
        data_dir: Path | None = None,
        active_adapter: str = "fixture",
        max_memory_fraction: float = 0.70,
        policy: SelectionPolicy | str = SelectionPolicy.AUTO,
    ) -> None:
        self.profiler = profiler
        self.residency = residency
        self.active_adapter = active_adapter
        self.max_memory_fraction = max_memory_fraction
        self.policy = policy if isinstance(policy, SelectionPolicy) else SelectionPolicy(str(policy))
        store = (data_dir / "memory_observations.json") if data_dir else None
        self.estimator = MemoryEstimator(store)
        self.reservations = ResourceReservations()
        self._previous_model_id: str | None = None
        self._manual_model_id: str | None = None

    def set_policy(self, policy: SelectionPolicy | str) -> None:
        self.policy = policy if isinstance(policy, SelectionPolicy) else SelectionPolicy(str(policy))

    def set_manual_model(self, model_id: str | None) -> None:
        self._manual_model_id = model_id

    def set_max_memory_fraction(self, fraction: float) -> None:
        self.max_memory_fraction = max(0.1, min(0.95, float(fraction)))

    def candidates_from_catalog(
        self,
        catalog: list[CatalogEntry] | list[dict[str, Any]],
        installed: list[InstalledModel] | None = None,
    ) -> list[ModelCandidate]:
        installed_ids = {m.id for m in (installed or [])}
        out: list[ModelCandidate] = []
        for raw in catalog:
            e = raw if isinstance(raw, CatalogEntry) else CatalogEntry.from_dict(dict(raw))
            # Prefer installed; catalog-only remote_api (fixture) always eligible
            if installed_ids and e.id not in installed_ids and e.weight_format != "remote_api":
                continue
            out.append(
                ModelCandidate(
                    model_id=e.id,
                    name=e.name,
                    version=e.version,
                    weight_format=e.weight_format,
                    quantization=e.quantization,
                    size_bytes=e.size_bytes,
                    context_window=e.context_window,
                    ram_mb_estimate=e.ram_mb_estimate,
                    vram_mb_estimate=e.vram_mb_estimate,
                    quality_by_task=dict(e.quality_by_task),
                    supported_runtimes=list(e.supported_runtimes),
                    capabilities=dict(e.capabilities),
                )
            )
        # Also allow installed user models not in catalog
        for m in installed or []:
            if any(c.model_id == m.id for c in out):
                continue
            out.append(
                ModelCandidate(
                    model_id=m.id,
                    name=m.name,
                    version=m.version,
                    weight_format=m.weight_format,
                    size_bytes=m.size_bytes,
                    supported_runtimes=list(m.compatible_runtimes),
                )
            )
        return out

    def plan(
        self,
        candidates: list[ModelCandidate],
        *,
        task_type: str = "general_reasoning",
        context_tokens: int = 4096,
        policy: SelectionPolicy | str | None = None,
        snapshot: ResourceSnapshot | None = None,
        required_capabilities: list[str] | None = None,
    ) -> SelectionDecision:
        snap = snapshot or self.profiler.monitor.refresh()
        self.residency.set_pressure(snap.memory.pressure)
        # Update reservation budget from usable pool
        decision_probe = select_model(
            snap,
            candidates,
            task_type=task_type,
            policy=policy or self.policy,
            context_tokens=context_tokens,
            estimator=self.estimator,
            active_adapter=self.active_adapter,
            manual_model_id=self._manual_model_id,
            previous_model_id=self._previous_model_id,
            max_memory_fraction=self.max_memory_fraction,
            reserved_ram_mb=self.reservations.snapshot()["used_ram_mb"],
            runtime=self.active_adapter,
            required_capabilities=required_capabilities,
        )
        self.reservations.set_budget(
            ram_mb=decision_probe.usable_ram_mb,
            vram_mb=int(decision_probe.usable_vram_mb or 0),
        )
        if decision_probe.selected_model_id:
            self._previous_model_id = decision_probe.selected_model_id
        return decision_probe

    async def prepare_inference(
        self,
        candidates: list[ModelCandidate],
        *,
        task_type: str = "general_reasoning",
        context_tokens: int = 4096,
        priority: str = TaskPriority.NORMAL.value,
        policy: SelectionPolicy | str | None = None,
    ) -> tuple[SelectionDecision, str | None]:
        """Select, reserve, load. Returns (decision, lease_id)."""
        decision = self.plan(
            candidates, task_type=task_type, context_tokens=context_tokens, policy=policy
        )
        if not decision.selected_model_id or not decision.estimate:
            return decision, None
        ram = decision.estimate.total_ram_mb
        vram = decision.estimate.total_vram_mb
        lease = self.reservations.acquire(
            model_id=decision.selected_model_id,
            ram_mb=ram,
            vram_mb=vram,
            priority=priority,
        )
        try:
            await self.residency.ensure_loaded(decision.selected_model_id, ram_mb=ram)
            self.residency.acquire_lease(decision.selected_model_id)
        except Exception:
            self.reservations.release(lease.lease_id)
            raise
        return decision, lease.lease_id

    def finish_inference(self, *, model_id: str, lease_id: str | None) -> None:
        self.residency.end_generation(model_id)
        self.residency.release_lease(model_id)
        if lease_id:
            self.reservations.mark_generation(lease_id, False)
            self.reservations.release(lease_id)

    def begin_inference(self, *, model_id: str, lease_id: str | None) -> None:
        self.residency.begin_generation(model_id)
        if lease_id:
            self.reservations.mark_generation(lease_id, True)


def simulate_snapshot(
    *,
    total_mb: int,
    available_mb: int,
    pressure: str = "normal",
    sequence: int = 1,
    cgroup_limit_mb: int | None = None,
    vram_total_mb: int | None = None,
    vram_free_mb: int | None = None,
    gpu_backend: str = "cuda",
) -> ResourceSnapshot:
    """Hardware simulation helper for tests (no physical GPU required)."""
    from ai_hub_local_runtime.profiler.types import CpuInfo, DiskInfo, GpuDevice

    gpus: list[GpuDevice] = []
    if vram_total_mb is not None:
        gpus.append(
            GpuDevice(
                index=0,
                name="sim-gpu",
                vendor="nvidia",
                vram_total_mb=vram_total_mb,
                vram_free_mb=vram_free_mb if vram_free_mb is not None else vram_total_mb,
                backend=gpu_backend,
                source="simulate",
            )
        )

    return ResourceSnapshot(
        at=0.0,
        memory=MemoryInfo(
            total_mb=total_mb,
            available_mb=available_mb,
            free_mb=available_mb,
            used_mb=max(0, total_mb - available_mb),
            pressure=pressure,  # type: ignore[arg-type]
            cgroup_limit_mb=cgroup_limit_mb,
        ),
        cpu=CpuInfo(logical_cores=8, physical_cores=4, arch="x86_64"),
        gpus=gpus,
        disk=DiskInfo(free_mb=100_000, total_mb=500_000, ok=True),
        os_name="sim",
        machine="sim",
        conservative=False,
        sequence=sequence,
    )
