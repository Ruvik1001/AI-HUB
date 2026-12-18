"""Task handler body for device.inference.chat — registered by Hub API (no agents→tasks edge)."""

from __future__ import annotations

from typing import Any

from ai_hub_agents.device_gateway.gateway import get_gateway


async def handle_device_inference_chat(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Does not run models in the API/worker process.
    Enqueues a device job; returns completed result or retryable awaiting_device.
    """
    hub_id = str(payload.get("hub_id") or "")
    user_id = str(payload.get("user_id") or "")
    job_id = payload.get("device_job_id")
    gw = get_gateway()
    if job_id:
        done = gw.completed(str(job_id))
        if done:
            return {
                "ok": True,
                "device_result": done.get("result"),
                "job_id": job_id,
                "executor": "device",
            }
        return {
            "ok": False,
            "error": "awaiting_device",
            "retryable": True,
            "job_id": job_id,
            "http_status": 202,
        }

    if not hub_id or not user_id:
        return {"ok": False, "error": "hub_id_and_user_id_required", "retryable": False}

    enq = gw.enqueue_inference(
        hub_id=hub_id,
        user_id=user_id,
        payload=dict(payload.get("inference") or payload),
        project_id=payload.get("project_id"),
        task_type=payload.get("task_type"),
        required_ram_mb=int(payload.get("required_ram_mb") or 0),
        required_vram_mb=int(payload.get("required_vram_mb") or 0),
        idempotency_key=payload.get("idempotency_key"),
        task_ref=payload.get("task_ref"),
        preferred_device_id=payload.get("preferred_device_id"),
    )
    jid = enq["job"]["job_id"]
    done = gw.completed(jid)
    if done:
        return {"ok": True, "device_result": done.get("result"), "job_id": jid, "executor": "device"}
    return {
        "ok": False,
        "error": "awaiting_device",
        "retryable": True,
        "job_id": jid,
        "selected_device_id": enq.get("selected_device_id"),
        "http_status": 202,
        "device_job_id": jid,
    }
