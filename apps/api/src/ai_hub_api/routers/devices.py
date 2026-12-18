from __future__ import annotations

import uuid

from ai_hub_agents.device_gateway.gateway import get_gateway
from ai_hub_agents.local_jobs import claim_next, complete, device_info, device_online, heartbeat
from ai_hub_core.audit import write_audit
from ai_hub_privacy.redaction import is_path_allowed, preview_context, redact_secrets
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_api.deps import AuthContext, get_current_user, get_db
from ai_hub_api.schemas import (
    BridgeContextPreview,
    DeviceSessionCreate,
)

router = APIRouter(tags=["devices", "bridge"])
_bearer = HTTPBearer(auto_error=False)


def _device_from_auth(
    credentials: HTTPAuthorizationCredentials | None,
    x_device_token: str | None,
):
    raw = None
    if x_device_token:
        raw = x_device_token.strip()
    elif credentials is not None:
        raw = credentials.credentials
    if not raw:
        raise HTTPException(status_code=401, detail="device_token_required")
    try:
        return get_gateway().authenticate_device(raw)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.post("/api/v1/devices/sessions")
async def create_device_session(
    body: DeviceSessionCreate,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    from hashlib import sha256

    from ai_hub_core.models import DeviceSession

    raw = uuid.uuid4().hex + uuid.uuid4().hex
    ds = DeviceSession(
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        device_name=body.device_name,
        token_hash=sha256(raw.encode()).hexdigest(),
    )
    session.add(ds)
    await write_audit(
        session,
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        action="device.session.create",
        details={"device": body.device_name},
    )
    await session.commit()
    return {"session_id": str(ds.id), "device_token": raw}


# ---- Stage 8: Local Runtime Device Gateway (outbound) ----


@router.post("/api/v1/devices/pair/start")
async def pair_start(
    body: dict | None = None,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    body = body or {}
    offer = get_gateway().start_pairing(
        hub_id=ctx.hub_id,
        user_id=str(ctx.user.id),
        device_name_hint=str(body.get("device_name") or ""),
    )
    return {"pairing": offer}


@router.post("/api/v1/devices/pair/complete")
async def pair_complete(body: dict) -> dict:
    """Runtime completes pairing with short-lived code (no user JWT required)."""
    code = str(body.get("code") or "").strip()
    if not code:
        raise HTTPException(400, "code_required")
    try:
        return get_gateway().complete_pairing(
            code=code,
            device_name=str(body.get("device_name") or "local-runtime"),
            runtime_version=str(body.get("runtime_version") or "0.1.0"),
            capabilities=body.get("capabilities") if isinstance(body.get("capabilities"), dict) else {},
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/api/v1/devices/mine")
async def devices_mine(ctx: AuthContext = Depends(get_current_user)) -> dict:
    return {"devices": get_gateway().list_devices(hub_id=ctx.hub_id, user_id=str(ctx.user.id))}


@router.post("/api/v1/devices/{device_id}/revoke")
async def devices_revoke(
    device_id: str,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    try:
        return {"device": get_gateway().revoke(device_id, hub_id=ctx.hub_id, user_id=str(ctx.user.id))}
    except (KeyError, PermissionError) as exc:
        raise HTTPException(404 if isinstance(exc, KeyError) else 403, str(exc)) from exc


@router.post("/api/v1/devices/{device_id}/rotate")
async def devices_rotate(
    device_id: str,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    try:
        return get_gateway().rotate(device_id, hub_id=ctx.hub_id, user_id=str(ctx.user.id))
    except (KeyError, PermissionError) as exc:
        raise HTTPException(404 if isinstance(exc, KeyError) else 403, str(exc)) from exc


@router.patch("/api/v1/devices/{device_id}/policy")
async def devices_policy(
    device_id: str,
    body: dict,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    try:
        return {
            "device": get_gateway().set_policy(
                device_id, hub_id=ctx.hub_id, user_id=str(ctx.user.id), policy=body
            )
        }
    except (KeyError, PermissionError) as exc:
        raise HTTPException(404 if isinstance(exc, KeyError) else 403, str(exc)) from exc


@router.post("/api/v1/devices/{device_id}/disable")
async def devices_disable(
    device_id: str,
    body: dict | None = None,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    disabled = True if body is None else bool(body.get("disabled", True))
    try:
        return {
            "device": get_gateway().set_disabled(
                device_id, hub_id=ctx.hub_id, user_id=str(ctx.user.id), disabled=disabled
            )
        }
    except (KeyError, PermissionError) as exc:
        raise HTTPException(404 if isinstance(exc, KeyError) else 403, str(exc)) from exc


@router.post("/api/v1/devices/runtime/heartbeat")
async def runtime_heartbeat(
    body: dict | None = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
) -> dict:
    body = body or {}
    device = _device_from_auth(credentials, x_device_token)
    try:
        snap = get_gateway().heartbeat(
            device,
            load=body.get("load") if isinstance(body.get("load"), dict) else None,
            capabilities=body.get("capabilities") if isinstance(body.get("capabilities"), dict) else None,
            runtime_version=body.get("runtime_version"),
            nonce=body.get("nonce"),
        )
    except PermissionError as exc:
        raise HTTPException(429 if "rate" in str(exc) else 401, str(exc)) from exc
    return {"device": snap, "ok": True}


@router.post("/api/v1/devices/jobs/claim")
async def devices_jobs_claim(
    body: dict | None = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
) -> dict:
    """Local Runtime outbound claim for device.inference.* (not VS Code local_* tools)."""
    body = body or {}
    device = _device_from_auth(credentials, x_device_token)
    gw = get_gateway()
    try:
        gw.heartbeat(
            device,
            load=body.get("load") if isinstance(body.get("load"), dict) else None,
            capabilities=body.get("capabilities") if isinstance(body.get("capabilities"), dict) else None,
            runtime_version=body.get("runtime_version"),
            nonce=body.get("nonce"),
        )
    except PermissionError as exc:
        raise HTTPException(429 if "rate" in str(exc) else 401, str(exc)) from exc
    offer = gw.claim(device)
    if not offer:
        return {"job": None, "lease": None, "device_id": device.device_id}
    return {"job": offer, "device_id": device.device_id}


@router.post("/api/v1/devices/jobs/lease/{lease_id}/accept")
async def devices_lease_accept(
    lease_id: str,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
) -> dict:
    device = _device_from_auth(credentials, x_device_token)
    try:
        lease = get_gateway().accept_lease(device, lease_id)
    except (KeyError, PermissionError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"lease": lease.to_dict()}


@router.post("/api/v1/devices/jobs/lease/{lease_id}/reject")
async def devices_lease_reject(
    lease_id: str,
    body: dict | None = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
) -> dict:
    device = _device_from_auth(credentials, x_device_token)
    try:
        lease = get_gateway().reject_lease(
            device, lease_id, reason=str((body or {}).get("reason") or "rejected")
        )
    except (KeyError, PermissionError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"lease": lease.to_dict()}


@router.post("/api/v1/devices/jobs/lease/{lease_id}/heartbeat")
async def devices_lease_heartbeat(
    lease_id: str,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
) -> dict:
    device = _device_from_auth(credentials, x_device_token)
    try:
        lease = get_gateway().lease_heartbeat(device, lease_id)
    except (KeyError, PermissionError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"lease": lease.to_dict()}


@router.post("/api/v1/devices/jobs/lease/{lease_id}/result")
async def devices_lease_result(
    lease_id: str,
    body: dict,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
) -> dict:
    device = _device_from_auth(credentials, x_device_token)
    idem = str(body.get("idempotency_key") or "").strip()
    if not idem:
        raise HTTPException(400, "idempotency_key_required")
    result = body.get("result") if isinstance(body.get("result"), dict) else body
    try:
        envelope = get_gateway().submit_result(
            device,
            lease_id=lease_id,
            result=result if isinstance(result, dict) else {"content": str(result)},
            fencing_token=int(body.get("fencing_token") or 0),
            idempotency_key=idem,
        )
    except (KeyError, PermissionError, ValueError) as exc:
        code = 403 if isinstance(exc, PermissionError) else 400
        raise HTTPException(code, str(exc)) from exc
    return envelope


@router.post("/api/v1/devices/inference/enqueue")
async def devices_inference_enqueue(
    body: dict,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    """Hub-side enqueue — always scoped to authenticated user (no cross-user assign)."""
    # Never allow assigning to another user's device via body.user_id
    return get_gateway().enqueue_inference(
        hub_id=ctx.hub_id,
        user_id=str(ctx.user.id),
        payload=dict(body.get("inference") or body),
        project_id=body.get("project_id"),
        task_type=body.get("task_type"),
        required_ram_mb=int(body.get("required_ram_mb") or 0),
        required_vram_mb=int(body.get("required_vram_mb") or 0),
        idempotency_key=body.get("idempotency_key"),
        preferred_device_id=body.get("preferred_device_id"),
    )


@router.post("/api/v1/devices/jobs/{job_id}/cancel")
async def devices_job_cancel(
    job_id: str,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    ok = get_gateway().cancel(job_id, hub_id=ctx.hub_id, user_id=str(ctx.user.id))
    if not ok:
        raise HTTPException(404, "job_not_found")
    return {"ok": True, "job_id": job_id, "cancelled": True}


@router.get("/api/v1/devices/jobs/{job_id}")
async def devices_job_get(
    job_id: str,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    done = get_gateway().completed(job_id)
    if not done:
        raise HTTPException(404, "job_not_found_or_pending")
    if done.get("user_id") and done["user_id"] != str(ctx.user.id):
        raise HTTPException(403, "forbidden")
    # completed envelope may not include user_id — check via gateway job store ownership on enqueue
    return done


# ---- Existing VS Code bridge (unchanged contract) ----


@router.post("/api/v1/devices/jobs/poll")
async def devices_jobs_poll(
    body: dict | None = None,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    """VS Code extension long-polls this to receive local_* tool jobs."""
    meta = None
    if isinstance(body, dict):
        raw = body.get("device")
        meta = raw if isinstance(raw, dict) else None
    heartbeat(str(ctx.user.id), meta=meta)
    job = claim_next(str(ctx.user.id))
    if not job:
        return {"job": None, "online": True, "device": device_info(str(ctx.user.id))}
    return {
        "job": {
            "id": job.id,
            "tool": job.tool,
            "args": job.args,
        },
        "online": True,
        "device": device_info(str(ctx.user.id)),
    }


@router.post("/api/v1/devices/jobs/{job_id}/result")
async def devices_jobs_result(
    job_id: str,
    body: dict,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    heartbeat(str(ctx.user.id))
    ok = bool(body.get("ok", True))
    result = body.get("result") if isinstance(body.get("result"), dict) else body
    job = complete(job_id, result if isinstance(result, dict) else {"ok": ok, "raw": result}, ok=ok)
    if not job or job.user_id != str(ctx.user.id):
        raise HTTPException(404, "job not found")
    return {"ok": True, "job_id": job_id, "status": job.status}


@router.get("/api/v1/devices/status")
async def devices_status(ctx: AuthContext = Depends(get_current_user)) -> dict:
    uid = str(ctx.user.id)
    return {
        "online": device_online(uid),
        "user_id": uid,
        "device": device_info(uid),
        "runtime_devices": get_gateway().list_devices(hub_id=ctx.hub_id, user_id=uid),
    }


@router.post("/api/v1/devices/deliver")
async def devices_deliver(
    body: dict,
    ctx: AuthContext = Depends(get_current_user),
) -> dict:
    """Explicit push to online VS Code (slash /send or UI)."""
    import asyncio

    from ai_hub_agents.local_jobs import run_local_tool

    text = str(body.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "text required")
    return await asyncio.to_thread(
        run_local_tool,
        "device_deliver",
        {
            "title": str(body.get("title") or "AI Hub"),
            "text": text[:20000],
            "path": body.get("path"),
            "file_id": body.get("file_id"),
        },
        user_id=str(ctx.user.id),
        hub_id=ctx.hub_id,
    )


@router.post("/api/v1/bridge/preview")
async def bridge_preview(
    body: BridgeContextPreview,
    ctx: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    safe_snips = []
    for s in body.snippets:
        path = s.get("path", "")
        if body.allow_roots and not is_path_allowed(path, body.allow_roots):
            continue
        safe_snips.append({"path": path, "content": redact_secrets(s.get("content", ""))})
    preview = preview_context(safe_snips)
    await write_audit(
        session,
        hub_id=ctx.hub_id,
        user_id=ctx.user.id,
        action="ide.context.preview",
        details={"total_chars": preview["total_chars"], "paths": [x["path"] for x in preview["snippets"]]},
    )
    await session.commit()
    return preview
