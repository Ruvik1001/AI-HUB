"""Resource participation policies — opt-in, windows, load gates."""

from __future__ import annotations

import time
from datetime import UTC, datetime

from ai_hub_agents.device_gateway.types import DeviceAvailability, DeviceRecord, ResourcePolicy


def participation_allowed(
    device: DeviceRecord,
    *,
    project_id: str | None,
    task_type: str | None,
    required_ram_mb: int = 0,
    required_vram_mb: int = 0,
    owner_initiated: bool = False,
) -> tuple[bool, str]:
    pol = device.resource_policy
    if not owner_initiated and not pol.participate_in_server_tasks:
        return False, "participation_disabled"
    avail = device.availability()
    if avail == DeviceAvailability.REVOKED:
        return False, "revoked"
    if avail == DeviceAvailability.DISABLED:
        return False, "disabled"
    if avail == DeviceAvailability.STALE_VERSION:
        return False, "stale_runtime_version"
    if avail == DeviceAvailability.OFFLINE:
        return False, "offline"
    if avail == DeviceAvailability.BUSY:
        return False, "user_busy"
    if not _in_availability_window(pol):
        return False, "outside_availability_window"
    if not owner_initiated:
        if pol.allowed_project_ids:
            if not project_id or project_id not in pol.allowed_project_ids:
                return False, "project_not_allowed"
        else:
            # Empty allowlist → no server projects permitted until user configures
            return False, "no_projects_allowlisted"
    if task_type and pol.allowed_task_types and task_type not in pol.allowed_task_types:
        return False, "task_type_not_allowed"
    # Resource fraction vs reported free
    free_ram = device.load.get("available_ram_mb")
    total_ram = device.load.get("total_ram_mb")
    if free_ram is not None and total_ram:
        budget = float(total_ram) * pol.max_ram_fraction
        if required_ram_mb and required_ram_mb > min(float(free_ram), budget):
            return False, "ram_budget"
    free_vram = device.load.get("available_vram_mb")
    total_vram = device.load.get("total_vram_mb")
    if required_vram_mb and free_vram is not None and total_vram:
        budget_v = float(total_vram) * pol.max_gpu_fraction
        if required_vram_mb > min(float(free_vram), budget_v):
            return False, "vram_budget"
    return True, "ok"


def _in_availability_window(pol: ResourcePolicy, *, now: float | None = None) -> bool:
    windows = pol.availability_windows
    if not windows:
        return True
    ts = now if now is not None else time.time()
    dt = datetime.fromtimestamp(ts, tz=UTC)
    dow = str(dt.weekday())  # 0=Mon
    hm = dt.strftime("%H:%M")
    for w in windows:
        w_dow = str(w.get("dow", "*"))
        if w_dow not in {"*", dow}:
            continue
        start = str(w.get("start") or "00:00")
        end = str(w.get("end") or "23:59")
        if start <= hm <= end:
            return True
    return False


def assert_owner(*, device: DeviceRecord, user_id: str, hub_id: str) -> None:
    if device.hub_id != hub_id or device.user_id != user_id:
        raise PermissionError("device_owner_mismatch")
