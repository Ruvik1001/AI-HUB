"""Assignment protocol: select device, lease, accept/reject, result, recovery."""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any

from ai_hub_agents.device_gateway.policies import participation_allowed
from ai_hub_agents.device_gateway.registry import DeviceRegistry
from ai_hub_agents.device_gateway.security import sanitize_inference_payload, validate_result_shape
from ai_hub_agents.device_gateway.types import DeviceRecord, InferenceLease


class DeviceJobQueue:
    """
    Durable-enough in-process queue for device.inference.* leases.
    Confirmed results are retained so device disconnect does not lose completed work.
    """

    def __init__(self, registry: DeviceRegistry, *, default_lease_sec: float = 120.0) -> None:
        self.registry = registry
        self.default_lease_sec = default_lease_sec
        self._lock = threading.RLock()
        self._pending: dict[str, dict[str, Any]] = {}  # job_id -> job
        self._leases: dict[str, InferenceLease] = {}  # lease_id
        self._by_job: dict[str, str] = {}  # job_id -> lease_id
        self._completed: dict[str, dict[str, Any]] = {}  # job_id -> result envelope
        self._result_keys: set[str] = set()  # idempotency

    def enqueue(
        self,
        *,
        hub_id: str,
        user_id: str,
        payload: dict[str, Any],
        project_id: str | None = None,
        task_type: str | None = None,
        required_ram_mb: int = 0,
        required_vram_mb: int = 0,
        idempotency_key: str | None = None,
        task_ref: str | None = None,
    ) -> dict[str, Any]:
        key = idempotency_key or str(uuid.uuid4())
        with self._lock:
            for j in self._pending.values():
                if j.get("idempotency_key") == key and j["user_id"] == user_id:
                    return j
            if key in {c.get("idempotency_key") for c in self._completed.values()}:
                for c in self._completed.values():
                    if c.get("idempotency_key") == key:
                        return c
            job_id = str(uuid.uuid4())
            job = {
                "job_id": job_id,
                "hub_id": hub_id,
                "user_id": user_id,
                "project_id": project_id,
                "task_type": task_type or str(payload.get("task_type") or "general_reasoning"),
                "payload": dict(payload),
                "required_ram_mb": required_ram_mb,
                "required_vram_mb": required_vram_mb,
                "idempotency_key": key,
                "task_ref": task_ref,
                "status": "pending",
                "created_at": time.time(),
                "assigned_device_id": None,
            }
            self._pending[job_id] = job
            return job

    def select_device(
        self,
        job: dict[str, Any],
        *,
        preferred_device_id: str | None = None,
    ) -> DeviceRecord | None:
        hub_id = job["hub_id"]
        user_id = job["user_id"]
        candidates = self.registry.list_for_user(hub_id=hub_id, user_id=user_id)
        if preferred_device_id:
            candidates = [d for d in candidates if d.device_id == preferred_device_id]
        scored: list[tuple[float, DeviceRecord]] = []
        for d in candidates:
            ok, reason = participation_allowed(
                d,
                project_id=job.get("project_id"),
                task_type=job.get("task_type"),
                required_ram_mb=int(job.get("required_ram_mb") or 0),
                required_vram_mb=int(job.get("required_vram_mb") or 0),
                owner_initiated=bool((job.get("payload") or {}).get("owner_initiated")),
            )
            if not ok:
                continue
            # Prefer fresher heartbeat + more free RAM
            free = float(d.load.get("available_ram_mb") or 0)
            score = free + (10.0 if d.last_seen else 0)
            scored.append((score, d))
        if not scored:
            return None
        scored.sort(key=lambda t: t[0], reverse=True)
        return scored[0][1]

    def claim_for_device(self, device: DeviceRecord) -> InferenceLease | None:
        """Outbound Runtime polls: offer one pending job owned by this user/hub."""
        self.expire_leases()
        with self._lock:
            for job in sorted(self._pending.values(), key=lambda j: j["created_at"]):
                if job["status"] != "pending":
                    continue
                if job["hub_id"] != device.hub_id or job["user_id"] != device.user_id:
                    continue
                # Another user can never claim
                ok, _reason = participation_allowed(
                    device,
                    project_id=job.get("project_id"),
                    task_type=job.get("task_type"),
                    required_ram_mb=int(job.get("required_ram_mb") or 0),
                    required_vram_mb=int(job.get("required_vram_mb") or 0),
                    owner_initiated=bool((job.get("payload") or {}).get("owner_initiated")),
                )
                if not ok:
                    continue
                safe = sanitize_inference_payload(
                    job["payload"], policy=device.resource_policy
                )
                lease_id = str(uuid.uuid4())
                fencing = int(time.time() * 1000) % 1_000_000
                lease = InferenceLease(
                    lease_id=lease_id,
                    job_id=job["job_id"],
                    device_id=device.device_id,
                    hub_id=device.hub_id,
                    user_id=device.user_id,
                    fencing_token=fencing,
                    expires_at=time.time() + self.default_lease_sec,
                    payload=safe,
                    status="leased",
                )
                job["status"] = "leased"
                job["assigned_device_id"] = device.device_id
                self._leases[lease_id] = lease
                self._by_job[job["job_id"]] = lease_id
                return lease
            return None

    def accept(self, lease_id: str, *, device_id: str) -> InferenceLease:
        with self._lock:
            lease = self._require_lease(lease_id, device_id=device_id)
            if lease.status not in {"leased", "accepted"}:
                raise ValueError(f"invalid_lease_status:{lease.status}")
            if time.time() > lease.expires_at:
                lease.status = "expired"
                self._requeue_job(lease.job_id)
                raise ValueError("lease_expired")
            lease.status = "accepted"
            return lease

    def reject(self, lease_id: str, *, device_id: str, reason: str = "rejected") -> InferenceLease:
        with self._lock:
            lease = self._require_lease(lease_id, device_id=device_id)
            lease.status = "rejected"
            self._requeue_job(lease.job_id)
            return lease

    def heartbeat_lease(self, lease_id: str, *, device_id: str, extend_sec: float | None = None) -> InferenceLease:
        with self._lock:
            lease = self._require_lease(lease_id, device_id=device_id)
            if lease.cancel_requested:
                lease.status = "cancelled"
                raise ValueError("cancelled")
            if time.time() > lease.expires_at:
                lease.status = "expired"
                self._requeue_job(lease.job_id)
                raise ValueError("lease_expired")
            lease.expires_at = time.time() + float(extend_sec or self.default_lease_sec)
            lease.status = "running"
            return lease

    def cancel_job(self, job_id: str, *, user_id: str, hub_id: str) -> bool:
        with self._lock:
            job = self._pending.get(job_id)
            if job and job["user_id"] == user_id and job["hub_id"] == hub_id:
                job["status"] = "cancelled"
                lid = self._by_job.get(job_id)
                if lid and lid in self._leases:
                    self._leases[lid].cancel_requested = True
                    self._leases[lid].status = "cancelled"
                return True
            return False

    def submit_result(
        self,
        lease_id: str,
        *,
        device_id: str,
        result: dict[str, Any],
        fencing_token: int,
        idempotency_key: str,
    ) -> dict[str, Any]:
        with self._lock:
            if idempotency_key in self._result_keys:
                # Duplicate delivery — return prior completion
                for c in self._completed.values():
                    if c.get("result_idempotency_key") == idempotency_key:
                        return c
                return {"ok": True, "duplicate": True, "status": "completed"}
            lease = self._require_lease(lease_id, device_id=device_id)
            if fencing_token != lease.fencing_token:
                raise PermissionError("fencing_token_mismatch")
            if lease.status in {"completed"}:
                return {"ok": True, "duplicate": True, "job_id": lease.job_id}
            if lease.cancel_requested:
                lease.status = "cancelled"
                raise ValueError("cancelled")
            ok, reason = validate_result_shape(result)
            if not ok:
                raise ValueError(reason)
            lease.status = "completed"
            lease.result = result
            lease.result_idempotency_key = idempotency_key
            self._result_keys.add(idempotency_key)
            job = self._pending.pop(lease.job_id, None) or {
                "job_id": lease.job_id,
                "hub_id": lease.hub_id,
                "user_id": lease.user_id,
                "idempotency_key": None,
            }
            envelope = {
                "ok": True,
                "job_id": lease.job_id,
                "lease_id": lease_id,
                "status": "completed",
                "result": result,
                "hub_id": lease.hub_id,
                "user_id": lease.user_id,
                "idempotency_key": job.get("idempotency_key"),
                "result_idempotency_key": idempotency_key,
                "task_ref": job.get("task_ref"),
                "completed_at": time.time(),
            }
            self._completed[lease.job_id] = envelope
            return envelope

    def get_completed(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._completed.get(job_id)

    def expire_leases(self) -> list[str]:
        expired: list[str] = []
        now = time.time()
        with self._lock:
            for lease in list(self._leases.values()):
                if lease.status in {"leased", "accepted", "running"} and now > lease.expires_at:
                    lease.status = "expired"
                    self._requeue_job(lease.job_id)
                    expired.append(lease.lease_id)
        return expired

    def _requeue_job(self, job_id: str) -> None:
        job = self._pending.get(job_id)
        if job and job["status"] not in {"cancelled", "completed"}:
            job["status"] = "pending"
            job["assigned_device_id"] = None
            self._by_job.pop(job_id, None)

    def _require_lease(self, lease_id: str, *, device_id: str) -> InferenceLease:
        lease = self._leases.get(lease_id)
        if not lease:
            raise KeyError("lease_not_found")
        if lease.device_id != device_id:
            raise PermissionError("lease_device_mismatch")
        return lease
