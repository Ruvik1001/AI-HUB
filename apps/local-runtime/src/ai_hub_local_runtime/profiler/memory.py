"""RAM / swap / commit / cgroup / pressure collectors."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Callable

from ai_hub_local_runtime.profiler.types import MemoryInfo, PressureLevel

ReadText = Callable[[str], str | None]


def _default_read(path: str) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return None


def collect_memory(
    *,
    read_text: ReadText | None = None,
    platform_name: str | None = None,
) -> MemoryInfo:
    """Collect memory facts. Missing fields stay None — never invented.

    When a custom ``read_text`` returns ``/proc/meminfo``, that path is used
    (enables Linux/cgroup unit tests on Windows/macOS hosts).
    """
    reader = read_text or _default_read
    info = MemoryInfo()
    plat = platform_name or sys.platform
    injected = read_text is not None and bool(reader("/proc/meminfo"))
    if injected:
        _linux_memory(info, reader)
    elif plat == "win32":
        _windows_memory(info)
    elif plat == "darwin":
        _darwin_memory(info)
    else:
        _linux_memory(info, reader)
    _apply_cgroup(info, reader)
    # Effective available under cgroup: min(host available, cgroup remaining)
    if info.cgroup_limit_mb is not None and info.cgroup_usage_mb is not None:
        cgroup_avail = max(0, info.cgroup_limit_mb - info.cgroup_usage_mb)
        if info.available_mb is None:
            info.available_mb = cgroup_avail
            info.notes.append("available_from_cgroup")
        else:
            info.available_mb = min(info.available_mb, cgroup_avail)
            info.notes.append("available_capped_by_cgroup")
        info.sources.append("cgroup")
    info.pressure = _pressure(info)
    if info.available_mb is None and info.total_mb is None:
        info.notes.append("memory_unobserved")
    return info


def _pressure(info: MemoryInfo) -> PressureLevel:
    if info.available_mb is None or info.total_mb is None or info.total_mb <= 0:
        # Linux pressure file may still inform
        return "unknown"
    ratio = info.available_mb / info.total_mb
    if ratio < 0.08:
        return "critical"
    if ratio < 0.18:
        return "warn"
    return "normal"


def _windows_memory(info: MemoryInfo) -> None:
    try:
        import ctypes
        from ctypes import wintypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", wintypes.DWORD),
                ("dwMemoryLoad", wintypes.DWORD),
                ("ullTotalPhys", ctypes.c_uint64),
                ("ullAvailPhys", ctypes.c_uint64),
                ("ullTotalPageFile", ctypes.c_uint64),
                ("ullAvailPageFile", ctypes.c_uint64),
                ("ullTotalVirtual", ctypes.c_uint64),
                ("ullAvailVirtual", ctypes.c_uint64),
                ("ullAvailExtendedVirtual", ctypes.c_uint64),
            ]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            info.notes.append("GlobalMemoryStatusEx_failed")
            return
        info.total_mb = int(stat.ullTotalPhys // (1024 * 1024))
        info.available_mb = int(stat.ullAvailPhys // (1024 * 1024))
        info.used_mb = max(0, info.total_mb - info.available_mb)
        info.free_mb = info.available_mb
        # Page file ≈ commit / swap analogue
        info.swap_total_mb = int(stat.ullTotalPageFile // (1024 * 1024))
        avail_pf = int(stat.ullAvailPageFile // (1024 * 1024))
        info.swap_used_mb = max(0, info.swap_total_mb - avail_pf)
        info.commit_limit_mb = info.swap_total_mb
        info.commit_used_mb = info.swap_used_mb
        info.sources.append("GlobalMemoryStatusEx")
    except Exception as exc:  # noqa: BLE001
        info.notes.append(f"windows_memory_error:{type(exc).__name__}")


def _darwin_memory(info: MemoryInfo) -> None:
    try:
        import subprocess

        total = _sysctl_int("hw.memsize")
        if total is not None:
            info.total_mb = int(total // (1024 * 1024))
            info.sources.append("sysctl:hw.memsize")
        # vm_stat page size + free/inactive ≈ available (best-effort)
        out = subprocess.check_output(["vm_stat"], text=True, timeout=5, stderr=subprocess.DEVNULL)
        page_size = 4096
        for line in out.splitlines():
            if "page size of" in line:
                parts = line.split()
                for i, p in enumerate(parts):
                    if p.isdigit() and i > 0:
                        page_size = int(p)
                        break
        pages: dict[str, int] = {}
        for line in out.splitlines():
            if ":" not in line:
                continue
            key, val = line.split(":", 1)
            digits = "".join(ch for ch in val if ch.isdigit())
            if digits:
                pages[key.strip()] = int(digits)
        free = pages.get("Pages free", 0)
        inactive = pages.get("Pages inactive", 0)
        speculative = pages.get("Pages speculative", 0)
        purgeable = pages.get("Pages purgeable", 0)
        available_pages = free + inactive + speculative + purgeable
        if available_pages > 0:
            info.available_mb = int(available_pages * page_size // (1024 * 1024))
            info.free_mb = int(free * page_size // (1024 * 1024))
            info.sources.append("vm_stat")
        if info.total_mb is not None and info.available_mb is not None:
            info.used_mb = max(0, info.total_mb - info.available_mb)
        # Swap
        swap = subprocess.check_output(
            ["sysctl", "-n", "vm.swapusage"], text=True, timeout=5, stderr=subprocess.DEVNULL
        )
        # "total = 1024.00M used = 200.00M free = 824.00M"
        import re

        m = re.search(
            r"total\s*=\s*([\d.]+)([MG]).*used\s*=\s*([\d.]+)([MG])",
            swap,
            re.I,
        )
        if m:
            info.swap_total_mb = _to_mb(float(m.group(1)), m.group(2))
            info.swap_used_mb = _to_mb(float(m.group(3)), m.group(4))
            info.sources.append("sysctl:vm.swapusage")
    except Exception as exc:  # noqa: BLE001
        info.notes.append(f"darwin_memory_error:{type(exc).__name__}")


def _to_mb(value: float, unit: str) -> int:
    u = unit.upper()
    if u == "G":
        return int(value * 1024)
    return int(value)


def _sysctl_int(name: str) -> int | None:
    import subprocess

    try:
        out = subprocess.check_output(
            ["sysctl", "-n", name], text=True, timeout=5, stderr=subprocess.DEVNULL
        )
        return int(out.strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _linux_memory(info: MemoryInfo, read_text: ReadText) -> None:
    raw = read_text("/proc/meminfo")
    if not raw:
        info.notes.append("proc_meminfo_unavailable")
        return
    kv: dict[str, int] = {}
    for line in raw.splitlines():
        if ":" not in line:
            continue
        k, rest = line.split(":", 1)
        parts = rest.split()
        if not parts:
            continue
        try:
            kb = int(parts[0])
        except ValueError:
            continue
        kv[k.strip()] = kb
    def mb(key: str) -> int | None:
        if key not in kv:
            return None
        return kv[key] // 1024

    info.total_mb = mb("MemTotal")
    info.free_mb = mb("MemFree")
    info.available_mb = mb("MemAvailable")
    if info.total_mb is not None and info.available_mb is not None:
        info.used_mb = max(0, info.total_mb - info.available_mb)
    info.swap_total_mb = mb("SwapTotal")
    info.swap_used_mb = None
    if info.swap_total_mb is not None and mb("SwapFree") is not None:
        info.swap_used_mb = max(0, info.swap_total_mb - (mb("SwapFree") or 0))
    info.sources.append("proc:meminfo")
    # PSI memory pressure (optional)
    psi = read_text("/proc/pressure/memory")
    if psi:
        info.sources.append("proc:pressure/memory")
        # some avg10=...; full indicates reclaim stall
        if "full avg10=" in psi:
            try:
                part = psi.split("full avg10=")[1].split()[0]
                avg10 = float(part)
                if avg10 > 20:
                    info.notes.append("psi_full_high")
            except (IndexError, ValueError):
                pass


def _apply_cgroup(info: MemoryInfo, read_text: ReadText) -> None:
    # cgroup v2
    max_raw = read_text("/sys/fs/cgroup/memory.max")
    cur_raw = read_text("/sys/fs/cgroup/memory.current")
    if max_raw is None:
        # cgroup v1
        max_raw = read_text("/sys/fs/cgroup/memory/memory.limit_in_bytes")
        cur_raw = read_text("/sys/fs/cgroup/memory/memory.usage_in_bytes")
    if max_raw is not None:
        max_raw = max_raw.strip()
        if max_raw != "max":
            try:
                limit = int(max_raw)
                # Ignore absurd host-sized "limits" that are effectively unlimited
                if limit > 0 and limit < (1 << 62):
                    info.cgroup_limit_mb = limit // (1024 * 1024)
            except ValueError:
                pass
    if cur_raw is not None:
        try:
            usage = int(cur_raw.strip())
            info.cgroup_usage_mb = usage // (1024 * 1024)
        except ValueError:
            pass


def effective_available_mb(info: MemoryInfo) -> int | None:
    """Available for allocation right now (cgroup-aware)."""
    return info.available_mb
