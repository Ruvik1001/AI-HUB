"""Backward-compatible resource helpers — prefer ``profiler.HardwareProfiler``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ai_hub_local_runtime.profiler.profiler import HardwareProfiler
from ai_hub_local_runtime.profiler.types import DiskInfo
from ai_hub_local_runtime.profiler.types import ResourceSnapshot as FullSnapshot


# Legacy Stage-3 disk-only snapshot shape kept for existing imports/tests.
class ResourceSnapshot:
    def __init__(
        self,
        free_disk_mb: int,
        total_disk_mb: int,
        data_dir: str,
        ok_disk: bool,
        detail: str = "",
    ) -> None:
        self.free_disk_mb = free_disk_mb
        self.total_disk_mb = total_disk_mb
        self.data_dir = data_dir
        self.ok_disk = ok_disk
        self.detail = detail

    def to_dict(self) -> dict[str, Any]:
        return {
            "free_disk_mb": self.free_disk_mb,
            "total_disk_mb": self.total_disk_mb,
            "data_dir": self.data_dir,
            "ok_disk": self.ok_disk,
            "detail": self.detail,
        }


def snapshot_disk(data_dir: Path, *, min_free_disk_mb: int | None = None, min_free_mb: int | None = None) -> ResourceSnapshot:
    # Accept both Stage-3 kwarg name and older callers
    minimum = min_free_mb if min_free_mb is not None else (min_free_disk_mb if min_free_disk_mb is not None else 512)
    profiler = HardwareProfiler(data_dir=data_dir, min_free_disk_mb=minimum)
    disk: DiskInfo = profiler._disk()
    return ResourceSnapshot(
        free_disk_mb=int(disk.free_mb or 0),
        total_disk_mb=int(disk.total_mb or 0),
        data_dir=str(disk.path or data_dir),
        ok_disk=bool(disk.ok),
        detail=disk.detail,
    )


def hardware_profile() -> dict[str, Any]:
    """Full profile via HardwareProfiler (Stage 4)."""
    return HardwareProfiler().profile()


def full_snapshot() -> FullSnapshot:
    return HardwareProfiler().snapshot()
