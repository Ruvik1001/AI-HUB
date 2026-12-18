"""Diagnostic report builder — no secrets, credentials, or prompt payloads."""

from __future__ import annotations

import platform
import sys
import time
from pathlib import Path
from typing import Any

from ai_hub_local_runtime.version import RUNTIME_API_VERSION, RUNTIME_VERSION


def build_diagnostics_report(
    *,
    cfg: Any | None = None,
    adapter: Any | None = None,
    pm: Any | None = None,
    residency: Any | None = None,
    profiler: Any | None = None,
    registry: Any | None = None,
    scheduler: Any | None = None,
    metrics: Any | None = None,
    gate: Any | None = None,
    pressure: Any | None = None,
    ready: bool | None = None,
    boot_error: str = "",
    adapter_status: dict[str, Any] | None = None,
    ide_version: str | None = None,
) -> dict[str, Any]:
    """Assemble a redacted self-check report for API and CLI."""
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    def _check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": ok, "detail": detail[:200]})
        if not ok and detail:
            errors.append(f"{name}:{detail[:120]}")

    versions = {
        "runtime": RUNTIME_VERSION,
        "api": RUNTIME_API_VERSION,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "ide": ide_version,
    }

    data_dir = None
    secret_present = False
    lock_held = False
    if cfg is not None:
        data_dir = str(getattr(cfg, "data_dir", ""))
        try:
            secret_path = Path(cfg.data_dir) / "secret.txt"
            secret_present = secret_path.is_file() and secret_path.stat().st_size > 0
            _check("secret_file_present", secret_present, "missing" if not secret_present else "")
        except OSError as exc:
            _check("secret_file_present", False, str(exc))
        try:
            lock_path = Path(cfg.data_dir) / "locks" / "runtime.lock"
            lock_held = lock_path.is_file()
            _check("lock_file", True, "present" if lock_held else "absent")
        except OSError as exc:
            _check("lock_file", False, str(exc))
        try:
            host = getattr(cfg, "host", "")
            loopback = host in {"127.0.0.1", "localhost", "::1"}
            _check("loopback_bind_config", loopback, host if not loopback else "")
        except Exception as exc:  # noqa: BLE001
            _check("loopback_bind_config", False, str(exc))

    hardware: dict[str, Any] = {}
    if profiler is not None:
        try:
            hardware = profiler.profile()
            _check("hardware_profile", bool(hardware), "")
        except Exception as exc:  # noqa: BLE001
            _check("hardware_profile", False, str(exc))
            errors.append(f"hardware:{exc}")

    models: dict[str, Any] = {}
    if registry is not None:
        try:
            installed = [m.to_dict() for m in registry.list_installed()]
            # Strip paths that might leak user home details beyond models root — keep ids only
            models = {
                "installed_count": len(installed),
                "installed_ids": [m.get("model_id") or m.get("id") for m in installed],
            }
            try:
                storage = registry.storage_info().to_dict()
                models["storage"] = {
                    k: storage[k]
                    for k in ("models_root", "used_bytes", "free_bytes", "cache_bytes")
                    if k in storage
                }
            except Exception:  # noqa: BLE001
                pass
            _check("model_registry", True)
        except Exception as exc:  # noqa: BLE001
            _check("model_registry", False, str(exc))

    processes: list[dict[str, Any]] = []
    if pm is not None:
        try:
            processes = pm.list_diagnostics()
            # Drop full argv beyond argv0 to avoid leaking model paths with secrets
            sanitized = []
            for p in processes:
                sanitized.append(
                    {
                        "name": p.get("name"),
                        "pid": p.get("pid"),
                        "alive": p.get("alive"),
                        "argv0": Path(str(p.get("argv0") or "")).name,
                        "returncode": p.get("returncode"),
                    }
                )
            processes = sanitized
            _check("process_manager", True, f"children={len(processes)}")
        except Exception as exc:  # noqa: BLE001
            _check("process_manager", False, str(exc))

    residency_snap: dict[str, Any] = {}
    if residency is not None:
        try:
            residency_snap = residency.snapshot()
            _check("residency", True, residency_snap.get("pressure", ""))
        except Exception as exc:  # noqa: BLE001
            _check("residency", False, str(exc))

    schedule: dict[str, Any] = {}
    if scheduler is not None:
        try:
            schedule = {
                "policy": getattr(scheduler.policy, "value", str(scheduler.policy)),
                "max_memory_fraction": getattr(scheduler, "max_memory_fraction", None),
                "reservations": scheduler.reservations.snapshot(),
            }
            _check("scheduler", True)
        except Exception as exc:  # noqa: BLE001
            _check("scheduler", False, str(exc))

    adapter_info: dict[str, Any] = {}
    if adapter is not None:
        try:
            adapter_info = {
                "name": getattr(adapter, "name", "unknown"),
                "status": adapter_status or {},
            }
            caps = adapter.capabilities()
            adapter_info["capabilities"] = caps.to_dict() if hasattr(caps, "to_dict") else {}
            # Honesty: tools must be false on Runtime path
            tools_ok = not bool(adapter_info["capabilities"].get("tools"))
            _check("adapter_tools_disabled", tools_ok, "tools_claimed" if not tools_ok else "")
            _check("adapter_present", True, adapter_info["name"])
        except Exception as exc:  # noqa: BLE001
            _check("adapter_present", False, str(exc))

    if ready is not None:
        _check("ready", bool(ready), boot_error or "")

    metrics_snap = metrics.snapshot() if metrics is not None and hasattr(metrics, "snapshot") else {}
    gate_snap = gate.snapshot() if gate is not None and hasattr(gate, "snapshot") else {}
    pressure_snap = (
        pressure.snapshot() if pressure is not None and hasattr(pressure, "snapshot") else {}
    )

    # Recent errors from metrics only (already truncated codes)
    recent_errors = list(metrics_snap.get("recent_errors") or [])[:16]

    return {
        "generated_at": time.time(),
        "versions": versions,
        "data_dir": data_dir,
        "secret_present": secret_present,
        "lock_file_present": lock_held,
        "ready": ready,
        "boot_error": (boot_error or "")[:300],
        "hardware": hardware,
        "models": models,
        "processes": processes,
        "residency": residency_snap,
        "scheduler": schedule,
        "adapter": adapter_info,
        "metrics": metrics_snap,
        "isolation": gate_snap,
        "pressure": pressure_snap,
        "self_check": {
            "ok": all(c["ok"] for c in checks) if checks else False,
            "checks": checks,
            "error_codes": recent_errors + errors[:8],
        },
        "redaction": {
            "secrets_excluded": True,
            "credentials_excluded": True,
            "prompt_payloads_excluded": True,
        },
    }


async def probe_loopback(host: str, port: int, timeout: float = 2.0) -> dict[str, Any]:
    """Optional live probe — used by CLI when Runtime may already be running."""
    import httpx

    base = f"http://{host}:{port}"
    out: dict[str, Any] = {"url": base, "reachable": False}
    try:
        async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
            h = await client.get(f"{base}/health")
            out["reachable"] = h.status_code == 200
            out["health"] = h.json() if h.status_code == 200 else {"status": h.status_code}
            r = await client.get(f"{base}/ready")
            out["ready_status"] = r.status_code
            if r.status_code in {200, 503}:
                out["ready_body"] = r.json()
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc)[:200]
    return out
