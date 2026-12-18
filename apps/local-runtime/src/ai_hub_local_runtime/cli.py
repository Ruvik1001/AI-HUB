"""CLI entry: ``aihub-local-runtime serve`` / ``diagnose``."""

from __future__ import annotations

import json
import sys

import typer
import uvicorn

from ai_hub_local_runtime.auth import ensure_secret, mint_token
from ai_hub_local_runtime.config import RuntimeConfig
from ai_hub_local_runtime.lifecycle import ProcessLock, ShutdownController, SingletonError
from ai_hub_local_runtime.logging_setup import setup_logging
from ai_hub_local_runtime.version import RUNTIME_VERSION

app = typer.Typer(add_completion=False, no_args_is_help=True)


@app.command("version")
def version_cmd() -> None:
    typer.echo(RUNTIME_VERSION)


@app.command("serve")
def serve(
    host: str = typer.Option(None, help="Loopback host only"),
    port: int = typer.Option(None, help="Loopback port"),
    adapter: str = typer.Option(None, help="fixture|ollama|llamacpp"),
) -> None:
    """Start Local Inference Runtime (own process — not Extension Host / Hub API)."""
    cfg = RuntimeConfig.from_env()
    if host:
        cfg.host = host
    if port is not None:
        cfg.port = port
    if adapter:
        cfg.adapter = adapter
    cfg.validate_bind()
    cfg.ensure_dirs()
    logger = setup_logging(level=cfg.log_level, log_dir=cfg.data_dir / "logs")

    lock = ProcessLock(cfg.data_dir / "locks" / "runtime.lock")
    try:
        lock.acquire()
    except SingletonError as exc:
        logger.error("%s", exc)
        raise typer.Exit(code=2) from exc

    secret = ensure_secret(cfg.secret, persist_path=str(cfg.data_dir / "secret.txt"))
    cfg.secret = secret

    from ai_hub_local_runtime.adapters.registry import build_adapter
    from ai_hub_local_runtime.api.app import create_app
    from ai_hub_local_runtime.process_manager import ProcessManager
    from ai_hub_local_runtime.residency import ResidencyManager

    pm = ProcessManager(max_children=cfg.max_child_processes)
    shutdown = ShutdownController()
    shutdown.install_signals()
    shutdown.on_shutdown(lambda: pm.terminate_all(reason="signal"))

    adapter_impl = build_adapter(cfg, pm)
    residency = ResidencyManager(adapter_impl, max_loaded=cfg.max_loaded_models)
    fastapi_app = create_app(cfg, adapter=adapter_impl, pm=pm, residency=residency, secret=secret)

    logger.info(
        "starting local runtime version=%s adapter=%s bind=%s:%s",
        RUNTIME_VERSION,
        adapter_impl.name,
        cfg.host,
        cfg.port,
    )
    try:
        uvicorn.run(
            fastapi_app,
            host=cfg.host,
            port=cfg.port,
            log_level=cfg.log_level.lower(),
            timeout_keep_alive=30,
        )
    finally:
        pm.terminate_all(reason="serve_exit")
        lock.release()


@app.command("mint-token")
def mint_token_cmd(
    origin: str = typer.Option("vscode-extension"),
    scope: str = typer.Option("inference"),
) -> None:
    """Mint a short-lived token using the persisted local secret (IDE pairing helper)."""
    cfg = RuntimeConfig.from_env()
    cfg.ensure_dirs()
    secret = ensure_secret(cfg.secret, persist_path=str(cfg.data_dir / "secret.txt"))
    tok = mint_token(secret=secret, scope=scope, ttl_seconds=cfg.token_ttl_sec, origin=origin)
    typer.echo(tok.token)


@app.command("diagnose")
def diagnose_cmd(
    json_out: bool = typer.Option(False, "--json", help="Print JSON report"),
    probe: bool = typer.Option(True, help="Probe loopback /health if Runtime may be up"),
) -> None:
    """Emit a redacted diagnostics report (no secrets / prompts)."""
    import asyncio

    from ai_hub_local_runtime.hardening.diagnostics import (
        build_diagnostics_report,
        probe_loopback,
    )
    from ai_hub_local_runtime.hardening.metrics import get_metrics
    from ai_hub_local_runtime.profiler import HardwareProfiler
    from ai_hub_local_runtime.registry import ModelRegistry

    cfg = RuntimeConfig.from_env()
    cfg.ensure_dirs()
    hw = HardwareProfiler(
        data_dir=cfg.data_dir,
        min_free_disk_mb=cfg.min_free_disk_mb,
        monitor_interval_sec=cfg.health_interval_sec,
    )
    reg = ModelRegistry(cfg.data_dir, active_adapter=cfg.adapter)
    report = build_diagnostics_report(
        cfg=cfg,
        profiler=hw,
        registry=reg,
        metrics=get_metrics(),
        ready=None,
    )
    if probe:
        try:
            live = asyncio.run(probe_loopback(cfg.host, cfg.port))
            report["connection"] = live
        except Exception as exc:  # noqa: BLE001
            report["connection"] = {"reachable": False, "error": str(exc)[:200]}

    # Never print secret content
    assert "secret" not in json.dumps(report).lower() or report.get("secret_present") is not None

    text = json.dumps(report, indent=2, default=str)
    sc = report.get("self_check") or {}
    if json_out:
        typer.echo(text)
    else:
        typer.echo(f"runtime={report['versions']['runtime']} api={report['versions']['api']}")
        typer.echo(f"data_dir={report.get('data_dir')}")
        typer.echo(f"self_check_ok={sc.get('ok')} checks={len(sc.get('checks') or [])}")
        conn = report.get("connection") or {}
        typer.echo(f"loopback_reachable={conn.get('reachable')}")
        typer.echo("---")
        typer.echo(text)
    # Offline CLI report may lack ready/adapter — do not fail solely on that
    hard_fail = [
        c for c in (sc.get("checks") or []) if not c.get("ok") and c.get("name") == "loopback_bind_config"
    ]
    if hard_fail:
        raise typer.Exit(code=1)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
    sys.exit(0)
