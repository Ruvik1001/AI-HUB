"""Local AI Platform E2E flows — real fixture engine + registry + router + gateway."""

from __future__ import annotations

import socket

import httpx
import pytest
from ai_hub_agents.device_gateway.gateway import reset_gateway_for_tests
from ai_hub_core.config import Settings
from ai_hub_llm.cost_optimizer import CostOptimizer
from ai_hub_llm.privacy_policies import InferencePrivacyPolicy
from ai_hub_llm.router import ModelRouter
from ai_hub_local_runtime.adapters.fixture import FixtureAdapter
from ai_hub_local_runtime.api.app import create_app
from ai_hub_local_runtime.auth import mint_token
from ai_hub_local_runtime.config import RuntimeConfig
from ai_hub_local_runtime.hardening.metrics import get_metrics, reset_metrics_for_tests
from ai_hub_local_runtime.process_manager import ProcessManager
from ai_hub_local_runtime.profiler import HardwareProfiler
from ai_hub_local_runtime.registry import ModelRegistry
from ai_hub_local_runtime.residency import ResidencyManager
from ai_hub_local_runtime.scheduler import AdaptiveScheduler, ModelCandidate, simulate_snapshot

pytestmark = [pytest.mark.local_runtime, pytest.mark.e2e]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def runtime_env(tmp_path, monkeypatch):
    data = tmp_path / "lr-data"
    monkeypatch.setenv("AIHUB_LR_DATA_DIR", str(data))
    monkeypatch.setenv("AIHUB_LR_ADAPTER", "fixture")
    monkeypatch.setenv("AIHUB_LR_SECRET", "e2e-secret-value-32chars-min!!!!")
    port = _free_port()
    cfg = RuntimeConfig.from_env()
    cfg.port = port
    cfg.data_dir = data
    cfg.adapter = "fixture"
    cfg.secret = "e2e-secret-value-32chars-min!!!!"
    cfg.ensure_dirs()
    reset_metrics_for_tests()
    return cfg


def _headers(secret: str) -> dict[str, str]:
    tok = mint_token(secret=secret, origin="vscode-extension")
    return {
        "Authorization": f"Bearer {tok.token}",
        "x-aihub-client": "e2e",
        "Origin": "vscode-webview://test",
    }


@pytest.mark.asyncio
async def test_e2e_manager_install_infer_schedule_fallback_stats(runtime_env):
    """
    Simulated Local AI Manager path:
    hardware → catalog/install+license → local chat → RAM shrink → reschedule →
    privacy-aware routing → metrics/cost updated.
    """
    from httpx import ASGITransport

    pm = ProcessManager(max_children=4)
    adapter = FixtureAdapter(runtime_env, pm)
    residency = ResidencyManager(adapter, max_loaded=2)
    hw = HardwareProfiler(data_dir=runtime_env.data_dir, min_free_disk_mb=1)
    reg = ModelRegistry(runtime_env.data_dir, active_adapter="fixture")
    sched = AdaptiveScheduler(
        hw, residency, data_dir=runtime_env.data_dir, active_adapter="llamacpp"
    )

    snaps = [
        simulate_snapshot(total_mb=32768, available_mb=28672, sequence=1),
        simulate_snapshot(total_mb=32768, available_mb=21504, cgroup_limit_mb=21504, sequence=2),
    ]
    idx = {"i": 0}

    def take():
        s = snaps[min(idx["i"], len(snaps) - 1)]
        idx["i"] += 1
        return s

    hw.monitor._take = take  # type: ignore[method-assign]

    app = create_app(
        runtime_env,
        adapter=adapter,
        pm=pm,
        residency=residency,
        secret=runtime_env.secret,
        profiler=hw,
        registry=reg,
        scheduler=sched,
    )
    transport = ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            async with app.router.lifespan_context(app):
                headers = _headers(runtime_env.secret)

                hw_resp = await client.get("/v1/hardware", headers=headers)
                assert hw_resp.status_code == 200
                assert isinstance(hw_resp.json(), dict)

                cat = await client.get("/v1/models/catalog", headers=headers)
                assert cat.status_code == 200
                assert any(m.get("id") == "catalog/fixture-tiny" for m in cat.json().get("models") or [])

                preview = await client.get("/v1/models/preview/catalog/fixture-tiny", headers=headers)
                assert preview.status_code == 200

                inst = await client.post(
                    "/v1/models/install",
                    json={
                        "model_id": "catalog/fixture-tiny",
                        "confirm_install": True,
                        "confirm_license": True,
                    },
                    headers=headers,
                )
                assert inst.status_code == 200, inst.text
                assert inst.json().get("state") == "installed"

                loaded = await client.post(
                    "/v1/models/catalog/fixture-tiny/load",
                    headers=headers,
                )
                assert loaded.status_code == 200, loaded.text
                assert loaded.json().get("loaded") == "fixture-tiny"

                chat = await client.post(
                    "/v1/chat/completions",
                    json={
                        "messages": [{"role": "user", "content": "e2e-local"}],
                        "model": "catalog/fixture-tiny",
                    },
                    headers=headers,
                )
                assert chat.status_code == 200, chat.text
                assert chat.json()["choices"][0]["message"]["content"]

                cands = [
                    ModelCandidate(
                        model_id="local/large-reasoner",
                        name="Large",
                        size_bytes=13_000_000_000,
                        ram_mb_estimate=16000,
                        quality_by_task={"general_reasoning": 0.9},
                        supported_runtimes=["llamacpp"],
                    ),
                    ModelCandidate(
                        model_id="local/compact-reasoner",
                        name="Compact",
                        size_bytes=1_800_000_000,
                        ram_mb_estimate=4500,
                        quality_by_task={"general_reasoning": 0.5},
                        supported_runtimes=["llamacpp"],
                    ),
                ]
                # Reset sim snapshots — prior API calls may have advanced the monitor
                idx["i"] = 0
                d1 = sched.plan(cands, task_type="general_reasoning", context_tokens=4096)
                assert d1.selected_model_id == "local/large-reasoner"
                d2 = sched.plan(cands, task_type="general_reasoning", context_tokens=4096)
                assert d2.selected_model_id != "local/large-reasoner"

                budget = await client.post(
                    "/v1/hardware/budget",
                    json={"required_ram_mb": 200_000, "required_vram_mb": 0, "context_tokens": 4096},
                    headers=headers,
                )
                assert budget.status_code == 200
                assert budget.json()["budget"]["fit"] is False

                router = ModelRouter(Settings(llm_mock=True), mock=True)
                allowed = await router.chat(
                    messages=[{"role": "user", "content": "x"}],
                    privacy_policy=InferencePrivacyPolicy.LOCAL_PREFERRED.value,
                    allow_cloud_fallback=True,
                )
                assert allowed.content is not None

                metrics = await client.get("/v1/metrics", headers=headers)
                assert metrics.status_code == 200
                counters = metrics.json()["metrics"]["counters"]
                assert counters.get("local_requests", 0) >= 1
                assert get_metrics().snapshot()["derived"]["local_success_rate"] is not None

                cost = CostOptimizer()
                cost.record(
                    estimated_cost_usd=0.0,
                    confirmed_cost_usd=0.0,
                    usage_missing=False,
                    prompt_tokens=1,
                    completion_tokens=1,
                    model="fixture-tiny",
                    provider="fixture",
                    executor="device",
                    fallback_used=False,
                )
                agg = cost.analytics()
                assert agg.events >= 1
    finally:
        await adapter.stop()
        pm.terminate_all(reason="e2e_end")


def test_e2e_device_gateway_server_task():
    """Backend → Device Gateway → device claim → result (tools/shell forbidden)."""
    gw = reset_gateway_for_tests()
    offer = gw.start_pairing(hub_id="hub-e2e", user_id="user-e2e", device_name_hint="desk")
    out = gw.complete_pairing(
        code=offer["code"],
        device_name="desk-pc",
        runtime_version="0.1.0",
        capabilities={"chat": True, "tools": False},
    )
    device, token = out["device"], out["device_token"]
    rec0 = gw.authenticate_device(token)
    assert rec0.resource_policy.participate_in_server_tasks is False

    gw.set_policy(
        device["device_id"],
        hub_id="hub-e2e",
        user_id="user-e2e",
        policy={
            "participate_in_server_tasks": True,
            "allowed_project_ids": ["proj-1"],
            "max_ram_mb": 8192,
        },
    )
    rec = gw.authenticate_device(token)
    gw.heartbeat(
        rec,
        load={"cpu_fraction": 0.1, "available_ram_mb": 16000, "total_ram_mb": 32000},
        nonce="e2e-hb-1",
    )
    enq = gw.enqueue_inference(
        hub_id="hub-e2e",
        user_id="user-e2e",
        project_id="proj-1",
        payload={"messages": [{"role": "user", "content": "from-hub"}], "project_id": "proj-1"},
        required_ram_mb=512,
        task_type="coding",
    )
    offer_job = gw.claim(rec)
    assert offer_job is not None
    assert offer_job["payload"]["tools_forbidden"] is True
    assert offer_job["payload"]["shell_forbidden"] is True
    lease_id = offer_job["lease_id"]
    gw.accept_lease(rec, lease_id)
    r1 = gw.submit_result(
        rec,
        lease_id=lease_id,
        result={"content": "device-ok"},
        fencing_token=offer_job["fencing_token"],
        idempotency_key="e2e-res-1",
    )
    assert r1["status"] == "completed"
    done = gw.completed(enq["job"]["job_id"])
    assert done and done["result"]["content"] == "device-ok"
