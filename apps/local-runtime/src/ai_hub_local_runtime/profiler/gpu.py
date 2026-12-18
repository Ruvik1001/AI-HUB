"""GPU / VRAM collectors — NVIDIA, AMD ROCm, Apple Metal; unknown when unsure."""

from __future__ import annotations

import platform
import subprocess
import sys
from typing import Callable

from ai_hub_local_runtime.profiler.types import GpuDevice

RunCmd = Callable[[list[str]], str | None]


def _default_run(argv: list[str]) -> str | None:
    try:
        return subprocess.check_output(
            argv, text=True, timeout=8, stderr=subprocess.DEVNULL
        )
    except (OSError, subprocess.SubprocessError):
        return None


def collect_gpus(*, run_cmd: RunCmd | None = None) -> list[GpuDevice]:
    """Return detected GPUs. Empty list means none detected — not an invented device."""
    runner = run_cmd or _default_run
    devices: list[GpuDevice] = []
    devices.extend(_nvidia(runner))
    if not devices:
        devices.extend(_amd_rocm(runner))
    if sys.platform == "darwin":
        apple = _apple_metal(runner)
        if apple:
            devices.extend(apple)
    # Vulkan enumeration without a safe CLI → do not invent devices
    return devices


def _nvidia(run_cmd: RunCmd) -> list[GpuDevice]:
    out = run_cmd(
        [
            "nvidia-smi",
            "--query-gpu=index,name,memory.total,memory.free,driver_version",
            "--format=csv,noheader,nounits",
        ]
    )
    if not out:
        return []
    devices: list[GpuDevice] = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 4:
            continue
        try:
            idx = int(float(parts[0]))
            total = int(float(parts[2]))
            free = int(float(parts[3]))
        except ValueError:
            continue
        driver = parts[4] if len(parts) > 4 else None
        devices.append(
            GpuDevice(
                index=idx,
                name=parts[1] or None,
                vendor="nvidia",
                vram_total_mb=total,
                vram_free_mb=free,
                backend="cuda",
                unified_memory=False,
                driver_version=driver,
                source="nvidia-smi",
            )
        )
    return devices


def _amd_rocm(run_cmd: RunCmd) -> list[GpuDevice]:
    # Best-effort: product name list; VRAM often needs different flags — leave unknown if parse fails
    out = run_cmd(["rocm-smi", "--showproductname"])
    if not out:
        return []
    devices: list[GpuDevice] = []
    idx = 0
    for line in out.splitlines():
        if "Card series" in line or "Card model" in line or "GPU[" in line:
            name = line.split(":")[-1].strip() if ":" in line else line.strip()
            if not name or name.lower() == "n/a":
                continue
            devices.append(
                GpuDevice(
                    index=idx,
                    name=name,
                    vendor="amd",
                    vram_total_mb=None,  # unknown unless proven
                    vram_free_mb=None,
                    backend="rocm",
                    unified_memory=False,
                    source="rocm-smi",
                    notes=["vram_not_parsed_leave_unknown"],
                )
            )
            idx += 1
    mem = run_cmd(["rocm-smi", "--showmeminfo", "vram"])
    if mem and devices:
        # Attempt parse; on failure keep unknown
        try:
            totals = []
            for line in mem.splitlines():
                if "Total Memory" in line or "VRAM Total" in line:
                    digits = "".join(ch for ch in line if ch.isdigit())
                    if digits:
                        # often bytes
                        val = int(digits)
                        totals.append(val // (1024 * 1024) if val > 10_000 else val)
            for i, d in enumerate(devices):
                if i < len(totals) and totals[i] > 0:
                    d.vram_total_mb = totals[i]
                    d.notes = [n for n in d.notes if n != "vram_not_parsed_leave_unknown"]
        except Exception:
            pass
    return devices


def _apple_metal(run_cmd: RunCmd) -> list[GpuDevice]:
    """Apple Silicon: unified memory — do not invent discrete VRAM size."""
    machine = platform.machine().lower()
    brand = run_cmd(["sysctl", "-n", "machdep.cpu.brand_string"]) or ""
    is_apple_silicon = machine == "arm64" or "apple" in brand.lower()
    if not is_apple_silicon:
        # Intel Mac discrete GPU: no safe probe without inventing — return empty
        return []
    mem_raw = run_cmd(["sysctl", "-n", "hw.memsize"])
    total_mb = None
    if mem_raw and mem_raw.strip().isdigit():
        total_mb = int(mem_raw.strip()) // (1024 * 1024)
    name = brand.strip() if brand.strip() else "Apple Silicon GPU"
    return [
        GpuDevice(
            index=0,
            name=name,
            vendor="apple",
            # Unified memory: VRAM is not a separate pool — report unknown for discrete VRAM
            # and note unified; budget code uses system available RAM instead.
            vram_total_mb=None,
            vram_free_mb=None,
            backend="metal",
            unified_memory=True,
            source="sysctl+metal",
            notes=[
                "unified_memory",
                f"system_ram_mb={total_mb}" if total_mb is not None else "system_ram_unknown",
                "use_system_available_ram_for_fit",
            ],
        )
    ]
