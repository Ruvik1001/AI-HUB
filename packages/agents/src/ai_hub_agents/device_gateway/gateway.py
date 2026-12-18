"""Client Device Gateway facade used by Hub API."""

from __future__ import annotations

from typing import Any

from ai_hub_agents.device_gateway.assignment import DeviceJobQueue
from ai_hub_agents.device_gateway.registry import (
    DeviceRegistry,
    get_registry,
    reset_registry_for_tests,
)
from ai_hub_agents.device_gateway.types import DeviceRecord, InferenceLease, ResourcePolicy


class ClientDeviceGateway:
    def __init__(self, registry: DeviceRegistry | None = None) -> None:
        self.registry = registry or get_registry()
        self.jobs = DeviceJobQueue(self.registry)

    # --- pairing / identity ---
    def start_pairing(self, *, hub_id: str, user_id: str, device_name_hint: str = "") -> dict[str, Any]:
        offer = self.registry.start_pairing(
            hub_id=hub_id, user_id=user_id, device_name_hint=device_name_hint
        )
        return offer.to_dict()

    def complete_pairing(
        self,
        *,
        code: str,
        device_name: str,
        runtime_version: str = "0.1.0",
        capabilities: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        rec, raw = self.registry.complete_pairing(
            code=code,
            device_name=device_name,
            runtime_version=runtime_version,
            capabilities=capabilities,
        )
        return {"device": rec.to_dict(), "device_token": raw, "token_ttl_hint_sec": 0}  # rotate via API

    def authenticate_device(self, raw_token: str) -> DeviceRecord:
        return self.registry.authenticate(raw_token)

    def list_devices(self, *, hub_id: str, user_id: str) -> list[dict[str, Any]]:
        return [d.to_dict() for d in self.registry.list_for_user(hub_id=hub_id, user_id=user_id)]

    def revoke(self, device_id: str, *, hub_id: str, user_id: str) -> dict[str, Any]:
        return self.registry.revoke(device_id, user_id=user_id, hub_id=hub_id).to_dict()

    def rotate(self, device_id: str, *, hub_id: str, user_id: str) -> dict[str, Any]:
        raw = self.registry.rotate_credentials(device_id, user_id=user_id, hub_id=hub_id)
        rec = self.registry.get(device_id)
        assert rec is not None
        return {"device_token": raw, "credential_version": rec.credential_version, "device_id": device_id}

    def set_policy(
        self, device_id: str, *, hub_id: str, user_id: str, policy: dict[str, Any]
    ) -> dict[str, Any]:
        return self.registry.update_policy(
            device_id, user_id=user_id, hub_id=hub_id, policy=ResourcePolicy.from_dict(policy)
        ).to_dict()

    def set_disabled(
        self, device_id: str, *, hub_id: str, user_id: str, disabled: bool
    ) -> dict[str, Any]:
        return self.registry.set_disabled(
            device_id, user_id=user_id, hub_id=hub_id, disabled=disabled
        ).to_dict()

    def heartbeat(
        self,
        device: DeviceRecord,
        *,
        load: dict[str, Any] | None = None,
        capabilities: dict[str, Any] | None = None,
        runtime_version: str | None = None,
        nonce: str | None = None,
    ) -> dict[str, Any]:
        rec = self.registry.heartbeat(
            device,
            load=load,
            capabilities=capabilities,
            runtime_version=runtime_version,
            nonce=nonce,
        )
        self.jobs.expire_leases()
        try:
            from ai_hub_core.observability.metrics import set_device_connection

            set_device_connection(online=True)
        except Exception:  # noqa: BLE001
            pass
        return rec.to_dict()

    # --- assignment ---
    def enqueue_inference(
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
        preferred_device_id: str | None = None,
    ) -> dict[str, Any]:
        # Cross-user assign forbidden: job always scoped to user_id owner
        job = self.jobs.enqueue(
            hub_id=hub_id,
            user_id=user_id,
            payload=payload,
            project_id=project_id,
            task_type=task_type,
            required_ram_mb=required_ram_mb,
            required_vram_mb=required_vram_mb,
            idempotency_key=idempotency_key,
            task_ref=task_ref,
        )
        device = self.jobs.select_device(job, preferred_device_id=preferred_device_id)
        return {
            "job": job,
            "selected_device_id": device.device_id if device else None,
            "awaiting_claim": True,
        }

    def claim(self, device: DeviceRecord) -> dict[str, Any] | None:
        lease = self.jobs.claim_for_device(device)
        if not lease:
            return None
        return {
            "lease": lease.to_dict(),
            "job_id": lease.job_id,
            "lease_id": lease.lease_id,
            "fencing_token": lease.fencing_token,
            "expires_at": lease.expires_at,
            "payload": lease.payload,
        }

    def accept_lease(self, device: DeviceRecord, lease_id: str) -> InferenceLease:
        return self.jobs.accept(lease_id, device_id=device.device_id)

    def reject_lease(self, device: DeviceRecord, lease_id: str, reason: str = "rejected") -> InferenceLease:
        return self.jobs.reject(lease_id, device_id=device.device_id, reason=reason)

    def lease_heartbeat(self, device: DeviceRecord, lease_id: str) -> InferenceLease:
        return self.jobs.heartbeat_lease(lease_id, device_id=device.device_id)

    def submit_result(
        self,
        device: DeviceRecord,
        *,
        lease_id: str,
        result: dict[str, Any],
        fencing_token: int,
        idempotency_key: str,
    ) -> dict[str, Any]:
        return self.jobs.submit_result(
            lease_id,
            device_id=device.device_id,
            result=result,
            fencing_token=fencing_token,
            idempotency_key=idempotency_key,
        )

    def cancel(self, job_id: str, *, hub_id: str, user_id: str) -> bool:
        return self.jobs.cancel_job(job_id, user_id=user_id, hub_id=hub_id)

    def completed(self, job_id: str) -> dict[str, Any] | None:
        return self.jobs.get_completed(job_id)


_GW: ClientDeviceGateway | None = None


def get_gateway() -> ClientDeviceGateway:
    global _GW
    if _GW is None:
        _GW = ClientDeviceGateway()
    return _GW


def reset_gateway_for_tests() -> ClientDeviceGateway:
    global _GW
    reset_registry_for_tests()
    _GW = ClientDeviceGateway()
    return _GW
