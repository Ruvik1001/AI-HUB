"""Performance harness — records *measured* fixture timings only (never invented).

Environment metadata is attached to the result JSON. Heavy GPU models are not
required; this uses the official fixture engine. Marked ``load`` so default CI
can still run a short measure; full soak when AIHUB_LOCAL_AI_PERF=1.
"""

from __future__ import annotations

import json
import os
import platform
import socket
import time
from pathlib import Path

import httpx
import pytest
from ai_hub_local_runtime.adapters.fixture import FixtureAdapter
from ai_hub_local_runtime.api.app import create_app
from ai_hub_local_runtime.auth import mint_token
from ai_hub_local_runtime.config import RuntimeConfig
from ai_hub_local_runtime.process_manager import ProcessManager
from ai_hub_local_runtime.residency import ResidencyManager

pytestmark = [pytest.mark.local_runtime, pytest.mark.load]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.mark.asyncio
async def test_measure_fixture_runtime_performance(tmp_path, monkeypatch):
    from httpx import ASGITransport

    deep = os.getenv("AIHUB_LOCAL_AI_PERF", "").strip() in {"1", "true", "yes"}
    iterations = 8 if deep else 3

    data = tmp_path / "perf-data"
    monkeypatch.setenv("AIHUB_LR_DATA_DIR", str(data))
    monkeypatch.setenv("AIHUB_LR_ADAPTER", "fixture")
    secret = "perf-secret-value-32chars-min!!!!!"
    monkeypatch.setenv("AIHUB_LR_SECRET", secret)
    cfg = RuntimeConfig.from_env()
    cfg.data_dir = data
    cfg.adapter = "fixture"
    cfg.secret = secret
    cfg.port = _free_port()
    cfg.ensure_dirs()

    pm = ProcessManager(max_children=2)
    adapter = FixtureAdapter(cfg, pm)
    residency = ResidencyManager(adapter, max_loaded=1)
    app = create_app(cfg, adapter=adapter, pm=pm, residency=residency, secret=secret)
    transport = ASGITransport(app=app)

    result: dict = {
        "environment": {
            "os": platform.platform(),
            "python": platform.python_version(),
            "machine": platform.machine(),
            "adapter": "fixture",
            "model": "fixture-tiny",
            "quantization": "n/a-fixture",
            "context_size": "n/a-fixture",
            "hardware_profile": "host-unsimulated-fixture-only",
            "note": "Not a production GGUF benchmark; fixture engine only.",
        },
        "metrics": {},
        "samples": {},
    }

    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            t_boot = time.perf_counter()
            async with app.router.lifespan_context(app):
                boot_ms = (time.perf_counter() - t_boot) * 1000
                result["metrics"]["runtime_start_ms"] = round(boot_ms, 3)

                tok = mint_token(secret=secret, origin="vscode-extension")
                headers = {
                    "Authorization": f"Bearer {tok.token}",
                    "x-aihub-client": "perf",
                    "Origin": "vscode-webview://test",
                }

                t_load = time.perf_counter()
                await residency.ensure_loaded("fixture-tiny")
                result["metrics"]["model_load_ms"] = round((time.perf_counter() - t_load) * 1000, 3)

                latencies: list[float] = []
                for i in range(iterations):
                    t0 = time.perf_counter()
                    r = await client.post(
                        "/v1/chat/completions",
                        json={
                            "messages": [{"role": "user", "content": f"perf-{i}"}],
                            "model": "fixture-tiny",
                        },
                        headers=headers,
                    )
                    dt = (time.perf_counter() - t0) * 1000
                    assert r.status_code == 200, r.text
                    latencies.append(dt)

                result["metrics"]["api_latency_ms_avg"] = round(sum(latencies) / len(latencies), 3)
                result["metrics"]["api_latency_ms_min"] = round(min(latencies), 3)
                result["metrics"]["api_latency_ms_max"] = round(max(latencies), 3)
                result["metrics"]["first_token_ms"] = round(latencies[0], 3)
                # Fixture returns fixed short string — tokens/sec not meaningful for LLM quality
                result["metrics"]["tokens_per_sec"] = None
                result["metrics"]["tokens_per_sec_note"] = "not_applicable_for_fixture_engine"
                result["metrics"]["peak_ram_mb"] = None
                result["metrics"]["peak_vram_mb"] = None
                result["metrics"]["peak_note"] = "not_sampled_in_fixture_harness"
                result["samples"]["iterations"] = iterations

                t_unload = time.perf_counter()
                await adapter.unload_model("fixture-tiny")
                result["metrics"]["model_unload_ms"] = round((time.perf_counter() - t_unload) * 1000, 3)
    finally:
        await adapter.stop()
        pm.terminate_all(reason="perf_end")

    out_dir = Path(os.getenv("AIHUB_PERF_OUT") or (tmp_path / "perf-out"))
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "local_ai_fixture_perf.json"
    out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    assert result["metrics"]["runtime_start_ms"] > 0
    assert result["metrics"]["api_latency_ms_avg"] > 0
    # Prove we wrote measured data, not placeholders for required numeric fields
    assert isinstance(result["metrics"]["runtime_start_ms"], (int, float))
