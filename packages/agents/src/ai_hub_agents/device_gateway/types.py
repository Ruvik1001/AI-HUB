"""Client Device Gateway types (Scenario B — Hub → Local Runtime)."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class DeviceKind(str, Enum):
    RUNTIME = "runtime"  # Local Inference Runtime
    VSCODE = "vscode"  # existing IDE bridge (not used by this registry)


class DeviceAvailability(str, Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    BUSY = "busy"
    DISABLED = "disabled"
    REVOKED = "revoked"
    STALE_VERSION = "stale_version"


@dataclass
class ResourcePolicy:
    """User controls for server-task participation. Default: opt-in required."""

    participate_in_server_tasks: bool = False  # default OFF — no silent use
    max_ram_fraction: float = 0.5
    max_cpu_fraction: float = 0.5
    max_gpu_fraction: float = 0.5
    allowed_project_ids: list[str] = field(default_factory=list)  # empty = none until set
    allowed_task_types: list[str] = field(default_factory=list)  # empty = all if participate
    availability_windows: list[dict[str, str]] = field(default_factory=list)  # {dow,start,end} UTC
    pause_when_user_busy: bool = True
    user_busy_cpu_threshold: float = 0.75
    allow_secrets_in_payload: bool = False
    allow_private_files: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ResourcePolicy:
        data = data or {}
        return cls(
            participate_in_server_tasks=bool(data.get("participate_in_server_tasks", False)),
            max_ram_fraction=float(data.get("max_ram_fraction", 0.5)),
            max_cpu_fraction=float(data.get("max_cpu_fraction", 0.5)),
            max_gpu_fraction=float(data.get("max_gpu_fraction", 0.5)),
            allowed_project_ids=[str(x) for x in (data.get("allowed_project_ids") or [])],
            allowed_task_types=[str(x) for x in (data.get("allowed_task_types") or [])],
            availability_windows=list(data.get("availability_windows") or []),
            pause_when_user_busy=bool(data.get("pause_when_user_busy", True)),
            user_busy_cpu_threshold=float(data.get("user_busy_cpu_threshold", 0.75)),
            allow_secrets_in_payload=bool(data.get("allow_secrets_in_payload", False)),
            allow_private_files=bool(data.get("allow_private_files", False)),
        )


@dataclass
class DeviceRecord:
    device_id: str
    hub_id: str
    user_id: str
    device_name: str
    token_hash: str
    kind: str = DeviceKind.RUNTIME.value
    created_at: float = field(default_factory=time.time)
    last_seen: float | None = None
    revoked_at: float | None = None
    disabled: bool = False
    credential_version: int = 1
    runtime_version: str = ""
    min_runtime_version: str = "0.1.0"
    capabilities: dict[str, Any] = field(default_factory=dict)
    resource_policy: ResourcePolicy = field(default_factory=ResourcePolicy)
    # Live heartbeat metrics (non-secret)
    load: dict[str, Any] = field(default_factory=dict)
    nonce_seen: dict[str, float] = field(default_factory=dict)  # nonce -> expiry

    def to_dict(self, *, include_sensitive: bool = False) -> dict[str, Any]:
        d = {
            "device_id": self.device_id,
            "hub_id": self.hub_id,
            "user_id": self.user_id,
            "device_name": self.device_name,
            "kind": self.kind,
            "created_at": self.created_at,
            "last_seen": self.last_seen,
            "revoked_at": self.revoked_at,
            "disabled": self.disabled,
            "credential_version": self.credential_version,
            "runtime_version": self.runtime_version,
            "min_runtime_version": self.min_runtime_version,
            "capabilities": dict(self.capabilities),
            "resource_policy": self.resource_policy.to_dict(),
            "load": dict(self.load),
            "availability": self.availability().value,
        }
        if include_sensitive:
            d["token_hash"] = self.token_hash
        return d

    def availability(self, *, online_ttl: float = 60.0) -> DeviceAvailability:
        if self.revoked_at is not None:
            return DeviceAvailability.REVOKED
        if self.disabled:
            return DeviceAvailability.DISABLED
        if self.runtime_version and _version_lt(self.runtime_version, self.min_runtime_version):
            return DeviceAvailability.STALE_VERSION
        if self.last_seen is None or (time.time() - self.last_seen) > online_ttl:
            return DeviceAvailability.OFFLINE
        if float(self.load.get("cpu_fraction") or 0) >= self.resource_policy.user_busy_cpu_threshold:
            if self.resource_policy.pause_when_user_busy:
                return DeviceAvailability.BUSY
        return DeviceAvailability.ONLINE


@dataclass
class PairingOffer:
    code: str
    hub_id: str
    user_id: str
    expires_at: float
    device_name_hint: str = ""
    consumed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "hub_id": self.hub_id,
            "user_id": self.user_id,
            "expires_at": self.expires_at,
            "device_name_hint": self.device_name_hint,
            "consumed": self.consumed,
        }


@dataclass
class InferenceLease:
    lease_id: str
    job_id: str
    device_id: str
    hub_id: str
    user_id: str
    fencing_token: int
    expires_at: float
    payload: dict[str, Any]
    status: str = "leased"  # leased|accepted|rejected|running|completed|expired|cancelled
    result: dict[str, Any] | None = None
    result_idempotency_key: str | None = None
    cancel_requested: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _version_lt(a: str, b: str) -> bool:
    def parts(v: str) -> list[int]:
        out: list[int] = []
        for p in (v or "0").split("."):
            try:
                out.append(int("".join(ch for ch in p if ch.isdigit()) or "0"))
            except ValueError:
                out.append(0)
        return out or [0]

    pa, pb = parts(a), parts(b)
    n = max(len(pa), len(pb))
    pa += [0] * (n - len(pa))
    pb += [0] * (n - len(pb))
    return pa < pb
