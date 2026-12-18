"""CPU collectors — model, cores, load, instructions, optional temperature."""

from __future__ import annotations

import os
import platform
import sys
from pathlib import Path
from typing import Callable

from ai_hub_local_runtime.profiler.types import CpuInfo

ReadText = Callable[[str], str | None]


def _default_read(path: str) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return None


def collect_cpu(
    *,
    read_text: ReadText | None = None,
    platform_name: str | None = None,
) -> CpuInfo:
    reader = read_text or _default_read
    info = CpuInfo(
        arch=platform.machine() or None,
        logical_cores=os.cpu_count(),
    )
    plat = platform_name or sys.platform
    injected = read_text is not None and bool(reader("/proc/cpuinfo"))
    if injected:
        _linux_cpu(info, reader)
    elif plat == "win32":
        _windows_cpu(info)
    elif plat == "darwin":
        _darwin_cpu(info)
    else:
        _linux_cpu(info, reader)
    _load(info)
    _cgroup_cpu(info, reader)
    # Prefer injectable flags for instruction detection in tests
    if injected:
        _instructions_from_cpuinfo(info, reader("/proc/cpuinfo") or "")
    else:
        _instructions(info, reader)
    return info


def _instructions_from_cpuinfo(info: CpuInfo, raw: str) -> None:
    wanted = ("avx", "avx2", "avx512f", "sse4_2", "neon", "asimd")
    found: list[str] = []
    flags_line = ""
    for line in raw.splitlines():
        if line.startswith("flags") or line.startswith("Features"):
            flags_line = line.split(":", 1)[-1].lower()
            break
    for w in wanted:
        if w in flags_line.split():
            found.append(w)
    info.instructions = found
    if found:
        info.sources.append("proc:cpuinfo:flags")


def _windows_cpu(info: CpuInfo) -> None:
    try:
        import subprocess

        out = subprocess.check_output(
            ["wmic", "cpu", "get", "Name,NumberOfCores,NumberOfLogicalProcessors", "/value"],
            text=True,
            timeout=8,
            stderr=subprocess.DEVNULL,
        )
        data: dict[str, str] = {}
        for line in out.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip()
        if data.get("Name"):
            info.model = data["Name"]
        if data.get("NumberOfCores", "").isdigit():
            info.physical_cores = int(data["NumberOfCores"])
        if data.get("NumberOfLogicalProcessors", "").isdigit():
            info.logical_cores = int(data["NumberOfLogicalProcessors"])
        info.sources.append("wmic")
    except Exception as exc:  # noqa: BLE001
        info.notes.append(f"windows_cpu_error:{type(exc).__name__}")
        # Fallback: logical only from os.cpu_count already set


def _darwin_cpu(info: CpuInfo) -> None:
    try:
        import subprocess

        brand = subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"],
            text=True,
            timeout=5,
            stderr=subprocess.DEVNULL,
        ).strip()
        if brand:
            info.model = brand
            info.sources.append("sysctl:machdep.cpu.brand_string")
        phys = subprocess.check_output(
            ["sysctl", "-n", "hw.physicalcpu"], text=True, timeout=5, stderr=subprocess.DEVNULL
        ).strip()
        logical = subprocess.check_output(
            ["sysctl", "-n", "hw.logicalcpu"], text=True, timeout=5, stderr=subprocess.DEVNULL
        ).strip()
        if phys.isdigit():
            info.physical_cores = int(phys)
        if logical.isdigit():
            info.logical_cores = int(logical)
        info.sources.append("sysctl:hw.*cpu")
    except Exception as exc:  # noqa: BLE001
        info.notes.append(f"darwin_cpu_error:{type(exc).__name__}")


def _linux_cpu(info: CpuInfo, read_text: ReadText) -> None:
    raw = read_text("/proc/cpuinfo")
    if not raw:
        info.notes.append("proc_cpuinfo_unavailable")
        return
    model = None
    phys_ids: set[str] = set()
    core_ids: set[tuple[str, str]] = set()
    for block in raw.split("\n\n"):
        kv: dict[str, str] = {}
        for line in block.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                kv[k.strip()] = v.strip()
        if not kv:
            continue
        if model is None and kv.get("model name"):
            model = kv["model name"]
        if "physical id" in kv and "core id" in kv:
            core_ids.add((kv["physical id"], kv["core id"]))
            phys_ids.add(kv["physical id"])
    info.model = model
    if core_ids:
        info.physical_cores = len(core_ids)
    info.sources.append("proc:cpuinfo")


def _load(info: CpuInfo) -> None:
    try:
        if hasattr(os, "getloadavg"):
            load1, _, _ = os.getloadavg()
            info.load_1m = float(load1)
            info.sources.append("getloadavg")
            cores = info.logical_cores or os.cpu_count() or 1
            info.load_percent = min(100.0, round(100.0 * load1 / max(1, cores), 2))
    except (OSError, AttributeError):
        pass
    # Windows: no getloadavg — leave load unknown rather than invent
    if sys.platform == "win32" and info.load_percent is None:
        info.notes.append("load_unavailable_on_windows")


def _cgroup_cpu(info: CpuInfo, read_text: ReadText) -> None:
    # cgroup v2 cpu.max: "max" or "quota period"
    raw = read_text("/sys/fs/cgroup/cpu.max")
    if raw:
        parts = raw.strip().split()
        if len(parts) >= 2 and parts[0] != "max":
            try:
                quota = int(parts[0])
                period = int(parts[1])
                if period > 0 and quota > 0:
                    info.cgroup_quota_cores = round(quota / period, 3)
                    info.sources.append("cgroup:cpu.max")
            except ValueError:
                pass
        return
    # cgroup v1
    quota_s = read_text("/sys/fs/cgroup/cpu/cpu.cfs_quota_us")
    period_s = read_text("/sys/fs/cgroup/cpu/cpu.cfs_period_us")
    if quota_s and period_s:
        try:
            quota = int(quota_s.strip())
            period = int(period_s.strip())
            if quota > 0 and period > 0:
                info.cgroup_quota_cores = round(quota / period, 3)
                info.sources.append("cgroup:cpu.cfs")
        except ValueError:
            pass


def _instructions(info: CpuInfo, read_text: ReadText) -> None:
    """Detect a small safe allowlist of ISA flags — never claim unsupported ones."""
    wanted = ("avx", "avx2", "avx512f", "sse4_2", "neon", "asimd")
    found: list[str] = []
    if sys.platform.startswith("linux"):
        raw = read_text("/proc/cpuinfo") or ""
        flags_line = ""
        for line in raw.splitlines():
            if line.startswith("flags") or line.startswith("Features"):
                flags_line = line.split(":", 1)[-1].lower()
                break
        for w in wanted:
            if w in flags_line.split():
                found.append(w)
        if found:
            info.sources.append("proc:cpuinfo:flags")
    elif sys.platform == "darwin":
        # Leave empty unless we can sysctl known features without guessing
        try:
            import subprocess

            feats = subprocess.check_output(
                ["sysctl", "-n", "hw.optional.avx2_0"],
                text=True,
                timeout=3,
                stderr=subprocess.DEVNULL,
            ).strip()
            if feats == "1":
                found.append("avx2")
                info.sources.append("sysctl:hw.optional")
        except Exception:
            pass
    # Windows: do not invent instruction sets without a verified probe
    info.instructions = found
