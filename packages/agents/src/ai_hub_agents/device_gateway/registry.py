"""In-process device registry (tests + single-node). Durable DB optional later."""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any

from ai_hub_agents.device_gateway.auth import (
    NonceStore,
    RateLimiter,
    constant_time_token_match,
    hash_token,
    mint_device_token,
    mint_pairing_code,
)
from ai_hub_agents.device_gateway.types import DeviceRecord, PairingOffer, ResourcePolicy


class DeviceRegistry:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._devices: dict[str, DeviceRecord] = {}
        self._by_token_hash: dict[str, str] = {}
        self._pairing: dict[str, PairingOffer] = {}
        self.nonces = NonceStore()
        self.limiter = RateLimiter(max_events=120, window_sec=60.0)

    def start_pairing(
        self,
        *,
        hub_id: str,
        user_id: str,
        device_name_hint: str = "",
        ttl_sec: float = 600.0,
    ) -> PairingOffer:
        code = mint_pairing_code()
        offer = PairingOffer(
            code=code,
            hub_id=hub_id,
            user_id=user_id,
            expires_at=time.time() + ttl_sec,
            device_name_hint=device_name_hint,
        )
        with self._lock:
            self._pairing[code] = offer
        return offer

    def complete_pairing(
        self,
        *,
        code: str,
        device_name: str,
        runtime_version: str = "0.1.0",
        capabilities: dict[str, Any] | None = None,
    ) -> tuple[DeviceRecord, str]:
        with self._lock:
            offer = self._pairing.get(code.upper()) or self._pairing.get(code)
            if not offer or offer.consumed:
                raise ValueError("invalid_pairing_code")
            if time.time() > offer.expires_at:
                raise ValueError("pairing_code_expired")
            offer.consumed = True
            raw = mint_device_token()
            device_id = str(uuid.uuid4())
            rec = DeviceRecord(
                device_id=device_id,
                hub_id=offer.hub_id,
                user_id=offer.user_id,
                device_name=device_name or offer.device_name_hint or "local-runtime",
                token_hash=hash_token(raw),
                runtime_version=runtime_version,
                capabilities=dict(capabilities or {}),
                resource_policy=ResourcePolicy(participate_in_server_tasks=False),
                last_seen=time.time(),
            )
            self._devices[device_id] = rec
            self._by_token_hash[rec.token_hash] = device_id
            return rec, raw

    def authenticate(self, raw_token: str) -> DeviceRecord:
        th = hash_token(raw_token)
        with self._lock:
            did = self._by_token_hash.get(th)
            if not did:
                raise PermissionError("invalid_device_token")
            rec = self._devices[did]
            if rec.revoked_at is not None:
                raise PermissionError("device_revoked")
            if not constant_time_token_match(raw_token, rec.token_hash):
                raise PermissionError("invalid_device_token")
            return rec

    def rotate_credentials(self, device_id: str, *, user_id: str, hub_id: str) -> str:
        with self._lock:
            rec = self._require_owned(device_id, user_id=user_id, hub_id=hub_id)
            old_hash = rec.token_hash
            raw = mint_device_token()
            rec.token_hash = hash_token(raw)
            rec.credential_version += 1
            self._by_token_hash.pop(old_hash, None)
            self._by_token_hash[rec.token_hash] = device_id
            return raw

    def revoke(self, device_id: str, *, user_id: str, hub_id: str) -> DeviceRecord:
        with self._lock:
            rec = self._require_owned(device_id, user_id=user_id, hub_id=hub_id)
            rec.revoked_at = time.time()
            self._by_token_hash.pop(rec.token_hash, None)
            return rec

    def set_disabled(self, device_id: str, *, user_id: str, hub_id: str, disabled: bool) -> DeviceRecord:
        with self._lock:
            rec = self._require_owned(device_id, user_id=user_id, hub_id=hub_id)
            rec.disabled = disabled
            return rec

    def update_policy(
        self,
        device_id: str,
        *,
        user_id: str,
        hub_id: str,
        policy: ResourcePolicy | dict[str, Any],
    ) -> DeviceRecord:
        with self._lock:
            rec = self._require_owned(device_id, user_id=user_id, hub_id=hub_id)
            rec.resource_policy = (
                policy if isinstance(policy, ResourcePolicy) else ResourcePolicy.from_dict(policy)
            )
            return rec

    def heartbeat(
        self,
        device: DeviceRecord,
        *,
        load: dict[str, Any] | None = None,
        capabilities: dict[str, Any] | None = None,
        runtime_version: str | None = None,
        nonce: str | None = None,
    ) -> DeviceRecord:
        if not self.limiter.allow(f"hb:{device.device_id}"):
            raise PermissionError("rate_limited")
        if not self.nonces.check_and_remember(device.device_id, nonce):
            raise PermissionError("replay_nonce")
        with self._lock:
            rec = self._devices[device.device_id]
            rec.last_seen = time.time()
            if load:
                # Compact non-secret metrics only
                allowed = {
                    "cpu_fraction",
                    "available_ram_mb",
                    "total_ram_mb",
                    "available_vram_mb",
                    "total_vram_mb",
                    "user_busy",
                }
                rec.load = {k: load[k] for k in allowed if k in load}
            if capabilities:
                rec.capabilities = dict(capabilities)
            if runtime_version:
                rec.runtime_version = runtime_version
            return rec

    def get(self, device_id: str) -> DeviceRecord | None:
        with self._lock:
            return self._devices.get(device_id)

    def list_for_user(self, *, hub_id: str, user_id: str) -> list[DeviceRecord]:
        with self._lock:
            return [
                d
                for d in self._devices.values()
                if d.hub_id == hub_id and d.user_id == user_id and d.revoked_at is None
            ]

    def list_online_for_user(self, *, hub_id: str, user_id: str) -> list[DeviceRecord]:
        return [
            d
            for d in self.list_for_user(hub_id=hub_id, user_id=user_id)
            if d.availability().value == "online"
        ]

    def _require_owned(self, device_id: str, *, user_id: str, hub_id: str) -> DeviceRecord:
        rec = self._devices.get(device_id)
        if not rec:
            raise KeyError("device_not_found")
        if rec.user_id != user_id or rec.hub_id != hub_id:
            raise PermissionError("device_owner_mismatch")
        if rec.revoked_at is not None:
            raise PermissionError("device_revoked")
        return rec


# Process-wide default registry (Hub API single process)
_DEFAULT = DeviceRegistry()


def get_registry() -> DeviceRegistry:
    return _DEFAULT


def reset_registry_for_tests() -> DeviceRegistry:
    global _DEFAULT
    _DEFAULT = DeviceRegistry()
    return _DEFAULT
