"""HardwareProfiler facade — OS-aware sampling + budget + monitor."""

from __future__ import annotations

import platform
import shutil
import time
from pathlib import Path
from typing import Any, Callable

from ai_hub_local_runtime.profiler.budget import compute_fit_budget
from ai_hub_local_runtime.profiler.cpu import collect_cpu
from ai_hub_local_runtime.profiler.gpu import collect_gpus
from ai_hub_local_runtime.profiler.memory import collect_memory
from ai_hub_local_runtime.profiler.monitor import ResourceMonitor
from ai_hub_local_runtime.profiler.types import (
    DiskInfo,
    ModelFitBudget,
    ResourceSnapshot,
)

ReadText = Callable[[str], str | None]
RunCmd = Callable[[list[str]], str | None]


class HardwareProfiler:
    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        min_free_disk_mb: int = 512,
        read_text: ReadText | None = None,
        run_cmd: RunCmd | None = None,
        monitor_interval_sec: float = 5.0,
    ) -> None:
        self.data_dir = data_dir
        self.min_free_disk_mb = min_free_disk_mb
        self._read_text = read_text
        self._run_cmd = run_cmd
        self.monitor = ResourceMonitor(
            self.snapshot, interval_sec=monitor_interval_sec
        )
        self._active_tasks_mb = 0

    def set_active_tasks_mb(self, mb: int) -> None:
        self._active_tasks_mb = max(0, int(mb))

    def snapshot(self) -> ResourceSnapshot:
        memory = collect_memory(read_text=self._read_text)
        cpu = collect_cpu(read_text=self._read_text)
        gpus = collect_gpus(run_cmd=self._run_cmd)
        disk = self._disk()
        conservative = (
            memory.available_mb is None
            or memory.pressure == "unknown"
            or (memory.total_mb is None)
        )
        # Contradictory: available > total
        if (
            memory.available_mb is not None
            and memory.total_mb is not None
            and memory.available_mb > memory.total_mb
        ):
            memory.notes.append("contradictory_available_gt_total")
            memory.available_mb = memory.total_mb
            conservative = True
        return ResourceSnapshot(
            at=time.time(),
            memory=memory,
            cpu=cpu,
            gpus=gpus,
            disk=disk,
            os_name=platform.system() or None,
            os_release=platform.release() or None,
            machine=platform.machine() or None,
            conservative=conservative,
        )

    def _disk(self) -> DiskInfo:
        path = self.data_dir or Path.cwd()
        try:
            path.mkdir(parents=True, exist_ok=True)
            usage = shutil.disk_usage(str(path))
            free_mb = int(usage.free / (1024 * 1024))
            total_mb = int(usage.total / (1024 * 1024))
            ok = free_mb >= self.min_free_disk_mb
            return DiskInfo(
                free_mb=free_mb,
                total_mb=total_mb,
                path=str(path),
                ok=ok,
                detail="" if ok else f"low_disk free_mb={free_mb} min={self.min_free_disk_mb}",
                sources=["shutil.disk_usage"],
            )
        except OSError as exc:
            return DiskInfo(
                free_mb=None,
                total_mb=None,
                path=str(path),
                ok=False,
                detail=f"disk_error:{exc}",
                sources=[],
            )

    def profile(self) -> dict[str, Any]:
        """Full hardware profile dict for GET /v1/hardware."""
        snap = self.monitor.refresh()
        return snap.to_dict()

    def budget(
        self,
        *,
        required_ram_mb: int,
        required_vram_mb: int = 0,
        context_tokens: int = 0,
        force_refresh: bool = True,
    ) -> ModelFitBudget:
        snap = self.monitor.refresh() if force_refresh else (
            self.monitor.latest or self.monitor.refresh()
        )
        return compute_fit_budget(
            snap,
            required_ram_mb=required_ram_mb,
            required_vram_mb=required_vram_mb,
            context_tokens=context_tokens,
            active_tasks_mb=self._active_tasks_mb,
        )

    def before_task(
        self,
        *,
        required_ram_mb: int,
        required_vram_mb: int = 0,
        context_tokens: int = 0,
    ) -> tuple[ResourceSnapshot, ModelFitBudget]:
        """Mandatory re-evaluation before assigning a new local inference task."""
        snap = self.monitor.refresh()
        budget = compute_fit_budget(
            snap,
            required_ram_mb=required_ram_mb,
            required_vram_mb=required_vram_mb,
            context_tokens=context_tokens,
            active_tasks_mb=self._active_tasks_mb,
        )
        return snap, budget
