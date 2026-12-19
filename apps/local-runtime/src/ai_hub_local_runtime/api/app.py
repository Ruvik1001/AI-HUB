"""FastAPI app for Local Inference Runtime loopback API."""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from ai_hub_llm.inference.negotiation import LOCAL_AI_API_VERSION, negotiate_capabilities
from ai_hub_llm.inference.provider import ChatMessage, GenerateRequest
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from ai_hub_local_runtime.adapters.base import InferenceAdapter
from ai_hub_local_runtime.api.security import SecurityMiddleware
from ai_hub_local_runtime.auth import mint_token
from ai_hub_local_runtime.config import RuntimeConfig
from ai_hub_local_runtime.hardening.diagnostics import build_diagnostics_report
from ai_hub_local_runtime.hardening.isolation import (
    IsolationError,
    IsolationLimits,
    PressureController,
    RequestGate,
    run_with_timeout,
    validate_chat_input,
)
from ai_hub_local_runtime.hardening.metrics import get_metrics
from ai_hub_local_runtime.hardening.privilege import (
    PrivilegeError,
    assert_no_runtime_tool_execution,
)
from ai_hub_local_runtime.hardening.safe_log import log_event
from ai_hub_local_runtime.hardening.trace import Trace, new_correlation_id, set_request_ids
from ai_hub_local_runtime.model_refs import resolve_runtime_model_ref
from ai_hub_local_runtime.process_manager import ProcessManager
from ai_hub_local_runtime.profiler import HardwareProfiler
from ai_hub_local_runtime.registry import ModelRegistry, RegistrySecurityError
from ai_hub_local_runtime.residency import ResidencyManager
from ai_hub_local_runtime.resources import snapshot_disk
from ai_hub_local_runtime.scheduler import AdaptiveScheduler, SelectionPolicy
from ai_hub_local_runtime.version import RUNTIME_API_VERSION, RUNTIME_VERSION

log = logging.getLogger("ai_hub_local_runtime.api")


class ChatBody(BaseModel):
    model: str | None = None
    messages: list[dict[str, Any]] = Field(default_factory=list)
    max_tokens: int | None = None
    temperature: float | None = None
    stream: bool = False
    tools: list[dict[str, Any]] | None = None
    response_format: dict[str, Any] | None = None
    # Optional fit gate — when set, Runtime re-samples hardware and refuses if budget fails
    required_ram_mb: int | None = None
    required_vram_mb: int = 0
    context_tokens: int = 0


class TokenBody(BaseModel):
    scope: str = "inference"
    origin: str = "vscode-extension"
    ttl_seconds: int | None = None


class BudgetQuery(BaseModel):
    required_ram_mb: int = 4096
    required_vram_mb: int = 0
    context_tokens: int = 0


class InstallBody(BaseModel):
    model_id: str
    confirm_install: bool = False
    confirm_license: bool = False


class UserModelBody(BaseModel):
    path: str
    model_id: str
    name: str | None = None
    version: str = "0"
    license: str | None = None
    checksum_sha256: str | None = None
    confirm_install: bool = False
    confirm_license: bool = False
    license_requires_accept: bool = False


class CatalogUpdateBody(BaseModel):
    url: str | None = None
    path: str | None = None


class RelocateBody(BaseModel):
    path: str
    confirm: bool = False


class ScheduleBody(BaseModel):
    task_type: str = "general_reasoning"
    context_tokens: int = 4096
    policy: str | None = None
    max_memory_fraction: float | None = None
    manual_model_id: str | None = None
    required_capabilities: list[str] | None = None


class PolicyBody(BaseModel):
    policy: str
    max_memory_fraction: float | None = None
    manual_model_id: str | None = None


def create_app(
    cfg: RuntimeConfig,
    *,
    adapter: InferenceAdapter,
    pm: ProcessManager,
    residency: ResidencyManager,
    secret: str,
    profiler: HardwareProfiler | None = None,
    registry: ModelRegistry | None = None,
    scheduler: AdaptiveScheduler | None = None,
) -> FastAPI:
    seen_nonces: set[str] = set()
    started_at = time.time()
    hw = profiler or HardwareProfiler(
        data_dir=cfg.data_dir,
        min_free_disk_mb=cfg.min_free_disk_mb,
        monitor_interval_sec=cfg.health_interval_sec,
    )
    reg = registry or ModelRegistry(cfg.data_dir, active_adapter=cfg.adapter)
    sched = scheduler or AdaptiveScheduler(
        hw,
        residency,
        data_dir=cfg.data_dir,
        active_adapter=cfg.adapter,
    )
    limits = IsolationLimits(
        max_concurrent_inferences=cfg.max_concurrent_inferences,
        max_queue_depth=cfg.max_queue_depth,
        max_messages=cfg.max_messages,
        max_message_chars=cfg.max_message_chars,
        max_total_input_chars=cfg.max_total_input_chars,
        max_context_tokens=cfg.max_context_tokens,
        inference_timeout_sec=cfg.inference_timeout_sec,
        max_ram_fraction=cfg.max_ram_fraction,
        max_vram_fraction=cfg.max_vram_fraction,
    )
    gate = RequestGate(limits)
    pressure_ctl = PressureController()
    metrics = get_metrics()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.ready = False
        app.state.adapter = adapter
        app.state.pm = pm
        app.state.residency = residency
        app.state.cfg = cfg
        app.state.secret = secret
        app.state.profiler = hw
        app.state.registry = reg
        app.state.scheduler = sched
        app.state.gate = gate
        app.state.metrics = metrics
        app.state.pressure = pressure_ctl
        app.state.limits = limits
        try:
            disk = snapshot_disk(cfg.data_dir, min_free_mb=cfg.min_free_disk_mb)
            if not disk.ok_disk:
                log.error("low_disk: %s", disk.detail)
                app.state.ready = False
                app.state.boot_error = disk.detail
            else:
                await adapter.start()
                health = await adapter.health()
                app.state.ready = health.ok
                app.state.boot_error = "" if health.ok else health.detail
                if not health.ok:
                    log.error("adapter_unhealthy: %s", health.detail)
            await hw.monitor.start_background()
            hw.monitor.refresh()
        except Exception as exc:  # noqa: BLE001 — Runtime stays up; ready=false
            log.exception("adapter_start_failed")
            app.state.ready = False
            app.state.boot_error = str(exc)[:300]
        yield
        try:
            await hw.monitor.stop()
        except Exception:  # noqa: BLE001
            log.exception("monitor_stop_failed")
        try:
            await adapter.stop()
        except Exception:  # noqa: BLE001
            log.exception("adapter_stop_failed")
        pm.terminate_all(reason="lifespan_shutdown")

    application = FastAPI(
        title="AI-HUB Local Inference Runtime",
        version=RUNTIME_VERSION,
        lifespan=lifespan,
    )
    application.add_middleware(
        SecurityMiddleware,
        secret=secret,
        allowed_origins=cfg.allowed_origins,
        max_body_bytes=cfg.max_body_bytes,
        rate_limit_per_min=cfg.rate_limit_per_min,
        seen_nonces=seen_nonces,
    )

    @application.get("/health")
    async def health() -> dict[str, Any]:
        h = await adapter.health()
        return {
            "ok": h.ok and bool(getattr(application.state, "ready", False)),
            "runtime_version": RUNTIME_VERSION,
            "api_version": RUNTIME_API_VERSION,
            "adapter": adapter.name,
            "detail": h.detail or getattr(application.state, "boot_error", ""),
            "uptime_sec": round(time.time() - started_at, 3),
        }

    @application.get("/ready")
    async def ready() -> JSONResponse:
        is_ready = bool(getattr(application.state, "ready", False))
        body = {
            "ready": is_ready,
            "boot_error": getattr(application.state, "boot_error", ""),
        }
        return JSONResponse(body, status_code=200 if is_ready else 503)

    @application.get("/v1/version")
    async def version() -> dict[str, Any]:
        return {
            "runtime_version": RUNTIME_VERSION,
            "api_version": RUNTIME_API_VERSION,
            "contract_api_version": LOCAL_AI_API_VERSION,
            "upgrade": {
                "safe_if_same_major": True,
                "min_client_major": 1,
            },
        }

    @application.post("/v1/auth/token")
    async def issue_token(body: TokenBody, request: Request) -> dict[str, Any]:
        # Bootstrap with shared secret (IDE reads secret file / env). Not public LAN.
        bootstrap = request.headers.get("x-aihub-bootstrap") or ""
        if not hmac_bootstrap_ok(bootstrap, secret):
            raise HTTPException(status_code=401, detail="bootstrap_required")
        tok = mint_token(
            secret=secret,
            scope=body.scope,
            ttl_seconds=body.ttl_seconds or cfg.token_ttl_sec,
            origin=body.origin,
        )
        return {
            "access_token": tok.token,
            "token_type": "bearer",
            "expires_at": tok.expires_at,
            "scope": tok.scope,
            "origin": tok.origin,
        }

    @application.get("/v1/hardware")
    async def hardware() -> dict[str, Any]:
        return hw.profile()

    @application.get("/v1/hardware/snapshot")
    async def hardware_snapshot() -> dict[str, Any]:
        snap = hw.monitor.refresh()
        return snap.to_dict()

    @application.post("/v1/hardware/budget")
    async def hardware_budget(body: BudgetQuery) -> dict[str, Any]:
        snap, budget = hw.before_task(
            required_ram_mb=body.required_ram_mb,
            required_vram_mb=body.required_vram_mb,
            context_tokens=body.context_tokens,
        )
        return {"snapshot_sequence": snap.sequence, "budget": budget.to_dict()}

    @application.get("/v1/hardware/stream")
    async def hardware_stream() -> StreamingResponse:
        async def gen() -> AsyncIterator[bytes]:
            import json

            async for snap in hw.monitor.stream():
                yield f"data: {json.dumps(snap.to_dict())}\n\n".encode("utf-8")

        return StreamingResponse(gen(), media_type="text/event-stream")

    @application.post("/v1/schedule/select")
    async def schedule_select(body: ScheduleBody) -> dict[str, Any]:
        if body.max_memory_fraction is not None:
            sched.set_max_memory_fraction(body.max_memory_fraction)
        if body.manual_model_id is not None:
            sched.set_manual_model(body.manual_model_id)
        policy = body.policy or sched.policy.value
        try:
            SelectionPolicy(policy)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="unknown_policy") from exc
        cands = sched.candidates_from_catalog(
            reg.list_catalog(), installed=reg.list_installed()
        )
        decision = sched.plan(
            cands,
            task_type=body.task_type,
            context_tokens=body.context_tokens,
            policy=policy,
            required_capabilities=body.required_capabilities,
        )
        metrics.incr("scheduler_decisions")
        await residency.tick()
        return {
            "decision": decision.to_dict(),
            "reservations": sched.reservations.snapshot(),
            "residency": residency.snapshot(),
        }

    @application.post("/v1/schedule/policy")
    async def schedule_policy(body: PolicyBody) -> dict[str, Any]:
        try:
            sched.set_policy(body.policy)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="unknown_policy") from exc
        if body.max_memory_fraction is not None:
            sched.set_max_memory_fraction(body.max_memory_fraction)
        if body.manual_model_id is not None:
            sched.set_manual_model(body.manual_model_id)
        return {
            "policy": sched.policy.value,
            "max_memory_fraction": sched.max_memory_fraction,
            "manual_model_id": sched._manual_model_id,
        }

    @application.get("/v1/schedule/status")
    async def schedule_status() -> dict[str, Any]:
        return {
            "policy": sched.policy.value,
            "max_memory_fraction": sched.max_memory_fraction,
            "reservations": sched.reservations.snapshot(),
            "residency": residency.snapshot(),
        }

    @application.get("/v1/models")
    async def models() -> dict[str, Any]:
        """Installed models (registry) + adapter-reported runtime models."""
        installed = [m.to_dict() for m in reg.list_installed()]
        try:
            runtime_rows = await adapter.list_models()
        except Exception as exc:  # noqa: BLE001
            runtime_rows = []
            log.warning("adapter_list_models_failed: %s", exc)
        return {
            "object": "list",
            "installed": installed,
            "runtime": runtime_rows,
            "data": installed or runtime_rows,
        }

    @application.get("/v1/models/catalog")
    async def models_catalog(category: str | None = None) -> dict[str, Any]:
        rows = [e.to_dict() for e in reg.list_catalog(category=category)]
        return {"schema_version": 1, "models": rows}

    @application.get("/v1/models/preview/{model_id:path}")
    async def models_preview(model_id: str) -> dict[str, Any]:
        try:
            return reg.preview_install(model_id).to_dict()
        except RegistrySecurityError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/v1/models/install")
    async def models_install(body: InstallBody) -> dict[str, Any]:
        try:
            job = reg.install(
                body.model_id,
                confirm_install=body.confirm_install,
                confirm_license=body.confirm_license,
            )
            return job.to_dict()
        except RegistrySecurityError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/v1/models/user")
    async def models_user(body: UserModelBody) -> dict[str, Any]:
        from pathlib import Path

        try:
            installed = reg.install_user_file(
                src=Path(body.path),
                model_id=body.model_id,
                name=body.name,
                version=body.version,
                license_name=body.license,
                checksum_sha256=body.checksum_sha256,
                confirm_install=body.confirm_install,
                confirm_license=body.confirm_license,
                license_requires_accept=body.license_requires_accept,
            )
            return installed.to_dict()
        except RegistrySecurityError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.delete("/v1/models/{model_id:path}")
    async def models_delete(model_id: str, force: bool = False) -> dict[str, Any]:
        loaded = list(residency.snapshot().get("loaded") or [])
        try:
            reg.uninstall(model_id, force=force, loaded=loaded)
            return {"deleted": model_id}
        except RegistrySecurityError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.get("/v1/storage")
    async def storage() -> dict[str, Any]:
        return reg.storage_info().to_dict()

    @application.post("/v1/storage/cache/clear")
    async def storage_clear_cache() -> dict[str, Any]:
        freed = reg.clear_cache()
        return {"freed_bytes": freed, "storage": reg.storage_info().to_dict()}

    @application.post("/v1/storage/relocate")
    async def storage_relocate(body: RelocateBody) -> dict[str, Any]:
        if not body.confirm:
            raise HTTPException(status_code=400, detail="confirm_required")
        from pathlib import Path

        try:
            new_root = reg.relocate_storage(Path(body.path))
            return {"models_root": str(new_root), "storage": reg.storage_info().to_dict()}
        except RegistrySecurityError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/v1/models/catalog/update")
    async def catalog_update(body: CatalogUpdateBody) -> dict[str, Any]:
        from pathlib import Path

        try:
            if body.path:
                n = reg.update_catalog_from_file(Path(body.path))
            elif body.url:
                n = reg.update_catalog_from_url(body.url)
            else:
                raise HTTPException(status_code=400, detail="url_or_path_required")
            return {"models": n}
        except RegistrySecurityError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.get("/v1/capabilities")
    async def capabilities() -> dict[str, Any]:
        caps = adapter.capabilities().to_dict()
        caps.update(
            {
                "generate": True,
                "chat_completion": True,
                "cancellation": True,
                "health": True,
                "capability_discovery": True,
            }
        )
        return {
            "adapter": adapter.name,
            "capabilities": caps,
            "api_version": RUNTIME_API_VERSION,
        }

    @application.post("/v1/capabilities/negotiate")
    async def capabilities_negotiate(body: dict[str, Any]) -> dict[str, Any]:
        required = body.get("required") or []
        offered = adapter.capabilities().to_dict()
        offered.update(
            {
                "generate": True,
                "chat_completion": True,
                "cancellation": True,
                "health": True,
                "capability_discovery": True,
            }
        )
        result = negotiate_capabilities(
            required,
            offered,
            client_api_version=str(body.get("client_api_version") or LOCAL_AI_API_VERSION),
            server_api_version=RUNTIME_API_VERSION,
            allow_degrade=list(body.get("allow_degrade") or []),
        )
        return result.to_dict()

    @application.get("/v1/diagnostics")
    async def diagnostics(request: Request) -> dict[str, Any]:
        st = await adapter.status()
        ide_ver = request.headers.get("x-aihub-ide-version")
        return build_diagnostics_report(
            cfg=cfg,
            adapter=adapter,
            pm=pm,
            residency=residency,
            profiler=hw,
            registry=reg,
            scheduler=sched,
            metrics=metrics,
            gate=gate,
            pressure=pressure_ctl,
            ready=bool(getattr(application.state, "ready", False)),
            boot_error=str(getattr(application.state, "boot_error", "") or ""),
            adapter_status=st.to_dict(),
            ide_version=ide_ver,
        )

    @application.get("/v1/metrics")
    async def metrics_endpoint() -> dict[str, Any]:
        snap = hw.monitor.refresh()
        mem = snap.memory if hasattr(snap, "memory") else None
        metrics.set_gauge("ram_used_mb", float(getattr(mem, "used_mb", 0) or 0))
        metrics.set_gauge("ram_available_mb", float(getattr(mem, "available_mb", 0) or 0))
        metrics.set_gauge(
            "vram_used_mb",
            float(getattr(getattr(snap, "gpu", None), "used_mb", 0) or 0),
        )
        metrics.set_gauge("queue_depth", float(gate.snapshot().get("waiting") or 0))
        metrics.set_gauge("active_inferences", float(gate.snapshot().get("active") or 0))
        return {
            "metrics": metrics.snapshot(),
            "isolation": gate.snapshot(),
            "residency": residency.snapshot(),
            "pressure": pressure_ctl.snapshot(),
            "resource_sequence": getattr(snap, "sequence", None),
        }

    @application.post("/v1/models/{model_ref:path}/load")
    async def load_model(model_ref: str) -> dict[str, Any]:
        t0 = time.perf_counter()
        runtime_ref = resolve_runtime_model_ref(
            model_ref, installer=reg.installer, adapter_name=adapter.name
        ) or model_ref
        try:
            residency.clear_fault(runtime_ref)
            residency.clear_fault(model_ref)
            await residency.ensure_loaded(runtime_ref)
            metrics.observe_latency("model_load", (time.perf_counter() - t0) * 1000, ok=True)
            metrics.incr("model_switching")
        except Exception as exc:
            metrics.observe_latency("model_load", (time.perf_counter() - t0) * 1000, ok=False)
            metrics.record_error("model_load_failed")
            raise HTTPException(status_code=400, detail=str(exc)[:300]) from exc
        return {"loaded": runtime_ref, "requested": model_ref, "residency": residency.snapshot()}

    @application.post("/v1/models/{model_ref:path}/unload")
    async def unload_model(model_ref: str) -> dict[str, Any]:
        t0 = time.perf_counter()
        runtime_ref = resolve_runtime_model_ref(
            model_ref, installer=reg.installer, adapter_name=adapter.name
        ) or model_ref
        try:
            unloaded = await residency.unload(runtime_ref, force=True)
            if not unloaded:
                await adapter.unload_model(runtime_ref)
            metrics.observe_latency("model_unload", (time.perf_counter() - t0) * 1000, ok=True)
        except Exception as exc:
            metrics.observe_latency("model_unload", (time.perf_counter() - t0) * 1000, ok=False)
            raise HTTPException(status_code=400, detail=str(exc)[:300]) from exc
        return {"unloaded": runtime_ref, "requested": model_ref, "residency": residency.snapshot()}

    @application.post("/v1/chat/completions")
    async def chat_completions(body: ChatBody, request: Request) -> Any:
        if not getattr(application.state, "ready", False):
            raise HTTPException(status_code=503, detail="not_ready")

        correlation_id = request.headers.get("x-correlation-id") or new_correlation_id()
        task_id = request.headers.get("x-aihub-task-id")
        set_request_ids(correlation_id=correlation_id, task_id=task_id)
        trace = Trace("chat_completions")
        metrics.incr("local_requests")

        try:
            assert_no_runtime_tool_execution(tools=body.tools)
        except PrivilegeError as exc:
            metrics.incr("privilege_denied")
            metrics.record_error(exc.code)
            log_event(
                log,
                logging.WARNING,
                "privilege_denied",
                correlation_id=correlation_id,
                task_id=task_id,
                code=exc.code,
            )
            raise HTTPException(status_code=403, detail=exc.code) from exc

        try:
            validate_chat_input(
                body.messages,
                context_tokens=body.context_tokens,
                limits=limits,
            )
        except IsolationError as exc:
            metrics.incr("isolation_rejected")
            metrics.record_error(exc.code)
            raise HTTPException(status_code=413, detail=exc.code) from exc

        # Always re-sample before a new task (Docker/other processes may have changed RAM)
        hw.set_active_tasks_mb(len(residency.snapshot().get("loaded") or []) * 512)
        if body.required_ram_mb is not None:
            snap, budget = hw.before_task(
                required_ram_mb=body.required_ram_mb,
                required_vram_mb=body.required_vram_mb,
                context_tokens=body.context_tokens,
            )
            if not budget.fit:
                metrics.incr("oom_or_budget_reject")
                metrics.record_error("insufficient_resources")
                raise HTTPException(
                    status_code=507,
                    detail={
                        "error": "insufficient_resources",
                        "budget": budget.to_dict(),
                        "snapshot_sequence": snap.sequence,
                        "correlation_id": correlation_id,
                    },
                )
        else:
            snap = hw.monitor.refresh()

        # Memory pressure → safe eviction of idle residents
        mem = getattr(snap, "memory", None)
        pressure_level = getattr(mem, "pressure", "normal") if mem else "normal"
        residency.set_pressure(str(pressure_level))
        if pressure_level == "critical":
            metrics.incr("memory_pressure_critical")
            await pressure_ctl.on_pressure(
                "critical",
                evict_idle=residency.tick,
            )

        model_ref = resolve_runtime_model_ref(
            body.model, installer=reg.installer, adapter_name=adapter.name
        )
        load_span = trace.span("ensure_loaded", model=model_ref or "")
        if model_ref:
            t_load = time.perf_counter()
            try:
                await residency.ensure_loaded(model_ref)
                metrics.observe_latency(
                    "model_load", (time.perf_counter() - t_load) * 1000, ok=True
                )
            except Exception as exc:
                metrics.observe_latency(
                    "model_load", (time.perf_counter() - t_load) * 1000, ok=False
                )
                residency.mark_faulty(model_ref, str(exc))
                metrics.record_error("model_load_failed")
                load_span.end(ok=False)
                raise HTTPException(status_code=400, detail=str(exc)[:300]) from exc
        load_span.end(ok=True)

        # tools intentionally omitted — privilege boundary
        req = GenerateRequest(
            messages=[ChatMessage.from_dict(m) for m in body.messages if isinstance(m, dict)],
            model_ref=model_ref,
            max_tokens=body.max_tokens,
            temperature=body.temperature,
            tools=None,
            response_format=body.response_format,
            stream=body.stream,
            metadata={
                "resource_sequence": snap.sequence,
                "correlation_id": correlation_id,
                "task_id": task_id,
            },
        )

        if body.stream:
            async def _gated_stream() -> Any:
                async with gate.acquire():
                    metrics.set_gauge("queue_depth", float(gate.snapshot().get("waiting") or 0))
                    async for chunk in _stream_sse(
                        adapter, residency, req, metrics=metrics, correlation_id=correlation_id
                    ):
                        yield chunk

            try:
                # Acquire happens inside generator; pre-check queue
                snap_gate = gate.snapshot()
                if snap_gate["waiting"] >= limits.max_queue_depth and snap_gate["active"] >= limits.max_concurrent_inferences:
                    metrics.incr("queue_full")
                    raise IsolationError("queue_full")
            except IsolationError as exc:
                metrics.record_error(exc.code)
                raise HTTPException(status_code=429, detail=exc.code) from exc
            return StreamingResponse(_gated_stream(), media_type="text/event-stream")

        t0 = time.perf_counter()
        try:
            async with gate.acquire():
                metrics.set_gauge("queue_depth", float(gate.snapshot().get("waiting") or 0))
                metrics.set_gauge("active_inferences", float(gate.snapshot().get("active") or 0))
                infer_span = trace.span("inference", model=model_ref or "")
                if model_ref:
                    residency.begin_generation(model_ref)
                try:
                    result = await run_with_timeout(
                        adapter.generate(req),
                        limits.inference_timeout_sec,
                    )
                finally:
                    if model_ref:
                        residency.end_generation(model_ref)
                infer_span.end(ok=True)
        except IsolationError as exc:
            metrics.observe_latency("inference", (time.perf_counter() - t0) * 1000, ok=False)
            metrics.record_error(exc.code)
            status = 429 if exc.code == "queue_full" else 504 if exc.code == "inference_timeout" else 413
            raise HTTPException(status_code=status, detail=exc.code) from exc
        except Exception as exc:
            metrics.observe_latency("inference", (time.perf_counter() - t0) * 1000, ok=False)
            metrics.record_error("inference_failed")
            if model_ref:
                residency.mark_faulty(model_ref, str(exc))
            log_event(
                log,
                logging.ERROR,
                "inference_failed",
                correlation_id=correlation_id,
                task_id=task_id,
                error_class=type(exc).__name__,
            )
            raise HTTPException(status_code=502, detail=str(exc)[:300]) from exc

        elapsed_ms = (time.perf_counter() - t0) * 1000
        metrics.observe_latency("inference", elapsed_ms, ok=True)
        usage = result.usage or {}
        total_tokens = int(usage.get("total_tokens") or 0)
        if total_tokens > 0 and elapsed_ms > 0:
            metrics.set_gauge("tokens_per_sec", total_tokens / (elapsed_ms / 1000.0))
        finish = trace.finish(ok=True, model=result.model_ref)
        log_event(
            log,
            logging.INFO,
            "inference_ok",
            correlation_id=correlation_id,
            task_id=task_id,
            model=result.model_ref,
            latency_ms=round(elapsed_ms, 2),
        )
        return {
            "id": "chatcmpl-local",
            "object": "chat.completion",
            "model": result.model_ref,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": result.content,
                        "tool_calls": None,
                    },
                    "finish_reason": result.finish_reason or "stop",
                }
            ],
            "usage": result.usage,
            "provider_id": result.provider_id,
            "resource_sequence": snap.sequence,
            "correlation_id": correlation_id,
            "trace": finish.get("trace"),
        }

    @application.post("/v1/cancel/{request_id}")
    async def cancel(request_id: str) -> dict[str, Any]:
        ok = await adapter.cancel(request_id)
        metrics.incr("cancellation")
        return {"cancelled": ok, "request_id": request_id}

    return application


def hmac_bootstrap_ok(header_value: str, secret: str) -> bool:
    import hmac

    if not header_value or not secret:
        return False
    return hmac.compare_digest(header_value.strip(), secret)


async def _stream_sse(
    adapter: InferenceAdapter,
    residency: ResidencyManager,
    req: GenerateRequest,
    *,
    metrics: Any | None = None,
    correlation_id: str | None = None,
) -> AsyncIterator[bytes]:
    import json

    t0 = time.perf_counter()
    model_ref = req.model_ref
    if model_ref:
        residency.begin_generation(model_ref)
    try:
        async for chunk in adapter.stream(req):
            payload = {
                "id": "chatcmpl-local",
                "object": "chat.completion.chunk",
                "choices": [{"index": 0, "delta": {"content": chunk}, "finish_reason": None}],
                "correlation_id": correlation_id,
            }
            yield f"data: {json.dumps(payload)}\n\n".encode("utf-8")
        done = {
            "id": "chatcmpl-local",
            "object": "chat.completion.chunk",
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            "correlation_id": correlation_id,
        }
        yield f"data: {json.dumps(done)}\n\n".encode("utf-8")
        yield b"data: [DONE]\n\n"
        if metrics is not None:
            metrics.observe_latency("inference", (time.perf_counter() - t0) * 1000, ok=True)
    except Exception as exc:
        if metrics is not None:
            metrics.observe_latency("inference", (time.perf_counter() - t0) * 1000, ok=False)
            metrics.record_error("stream_failed")
        if model_ref:
            residency.mark_faulty(model_ref, str(exc))
        err = {"error": str(exc)[:300], "correlation_id": correlation_id}
        yield f"data: {json.dumps(err)}\n\n".encode("utf-8")
        yield b"data: [DONE]\n\n"
    finally:
        if model_ref:
            residency.end_generation(model_ref)
