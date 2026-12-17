"""Pending approval gate — durable Redis, atomic one-shot consume, fail-closed."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from ai_hub_core.redis_store import (
    get_redis,
    redis_get_json,
    redis_getdel_json,
    redis_set_json,
)

_DANGEROUS = re.compile(
    r"(?ix)"
    r"("
    r"\brm\s+"
    r"|\brmi\b"
    r"|\bprune\b"
    r"|\bdocker\s+(rm|rmi|stop|kill|prune|system\s+prune|volume\s+rm|network\s+rm)\b"
    r"|\bpodman\s+(rm|rmi|stop|kill|prune)\b"
    r"|\bsystemctl\s+(stop|restart|disable|mask|reset-failed)\b"
    r"|\breboot\b|\bshutdown\b|\bhalt\b|\bpoweroff\b"
    r"|\bkill\b|\bpkill\b|\bkillall\b"
    r"|\bdrop\s+(table|database|schema)\b"
    r"|\btruncate\b"
    r"|\bchmod\s+-R\b|\bchown\s+-R\b"
    r"|\bmkfs\b|\bdd\s+if="
    r"|\b>\s*/|\btee\s+/"
    r"|\biptables\b|\bufw\b"
    r"|\buserdel\b|\bdeluser\b"
    r")",
)

_HARD_BAN = re.compile(r"(?ix)\brm\s+-rf\s+/(?:\s|$)|mkfs\.|dd\s+if=.*of=/dev/")


class ApprovalStoreUnavailable(RuntimeError):
    """Raised when durable store is required but Redis is down."""


@dataclass
class PendingApproval:
    id: str
    user_id: str
    hub_id: str
    tool: str
    host: str
    command: str
    channel: str = "telegram"
    created_at: float = field(default_factory=time.time)
    expires_at: float = 0.0
    payload_digest: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def to_public(self) -> dict[str, Any]:
        return {
            "approval_id": self.id,
            "tool": self.tool,
            "host": self.host,
            "command": self.command,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "payload_digest": self.payload_digest,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "hub_id": self.hub_id,
            "tool": self.tool,
            "host": self.host,
            "command": self.command,
            "channel": self.channel,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "payload_digest": self.payload_digest,
            "meta": self.meta,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PendingApproval:
        return cls(
            id=str(data["id"]),
            user_id=str(data["user_id"]),
            hub_id=str(data["hub_id"]),
            tool=str(data.get("tool") or ""),
            host=str(data.get("host") or ""),
            command=str(data.get("command") or ""),
            channel=str(data.get("channel") or "telegram"),
            created_at=float(data.get("created_at") or time.time()),
            expires_at=float(data.get("expires_at") or 0),
            payload_digest=str(data.get("payload_digest") or ""),
            meta=dict(data.get("meta") or {}),
        )


_LOCK = threading.Lock()
_PENDING: dict[str, PendingApproval] = {}
_TTL_SEC = 15 * 60


def _memory_allowed() -> bool:
    # Explicit test/dev only — production compose must not set this.
    return os.getenv("AIHUB_APPROVALS_MEMORY", "").strip() in {"1", "true", "yes"}


def _redis_key(approval_id: str) -> str:
    return f"aihub:approval:{approval_id}"


def payload_digest(*, tool: str, host: str, command: str, meta: dict | None = None) -> str:
    body = json.dumps(
        {"tool": tool, "host": host, "command": command, "meta": meta or {}},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def is_hard_banned(command: str) -> bool:
    return bool(_HARD_BAN.search(command or ""))


def is_dangerous_command(command: str) -> bool:
    cmd = command or ""
    if is_hard_banned(cmd):
        return True
    return bool(_DANGEROUS.search(cmd))


def _purge_expired() -> None:
    now = time.time()
    dead = [
        k
        for k, v in _PENDING.items()
        if (v.expires_at and now > v.expires_at) or (now - v.created_at > _TTL_SEC)
    ]
    for k in dead:
        _PENDING.pop(k, None)


def create_pending(
    *,
    user_id: str,
    hub_id: str,
    tool: str,
    host: str,
    command: str,
    channel: str = "telegram",
    meta: dict | None = None,
    require_durable: bool = True,
) -> PendingApproval:
    now = time.time()
    digest = payload_digest(tool=tool, host=host, command=command, meta=meta)
    item = PendingApproval(
        id=secrets.token_urlsafe(32),
        user_id=str(user_id),
        hub_id=hub_id,
        tool=tool,
        host=host,
        command=command,
        channel=channel,
        created_at=now,
        expires_at=now + _TTL_SEC,
        payload_digest=digest,
        meta=meta or {},
    )
    stored = redis_set_json(_redis_key(item.id), item.to_dict(), ttl_sec=_TTL_SEC)
    if stored:
        # Verify write landed (no silent fail).
        if redis_get_json(_redis_key(item.id)) is None:
            raise ApprovalStoreUnavailable("Approval write not readable from Redis")
        return item
    if require_durable and not _memory_allowed():
        raise ApprovalStoreUnavailable(
            "Durable approval store (Redis) unavailable; refusing dangerous operation"
        )
    with _LOCK:
        _purge_expired()
        _PENDING[item.id] = item
    return item


def get_pending(approval_id: str) -> PendingApproval | None:
    data = redis_get_json(_redis_key(approval_id))
    if data:
        item = PendingApproval.from_dict(data)
        if item.expires_at and time.time() > item.expires_at:
            return None
        return item
    if not _memory_allowed():
        return None
    with _LOCK:
        _purge_expired()
        return _PENDING.get(approval_id)


def take_pending(approval_id: str, *, user_id: str, expected_digest: str | None = None) -> PendingApproval | None:
    """Atomically consume approval (Redis GETDEL). Optional digest re-check."""
    data = redis_getdel_json(_redis_key(approval_id))
    item: PendingApproval | None = None
    if data:
        item = PendingApproval.from_dict(data)
    elif _memory_allowed():
        with _LOCK:
            _purge_expired()
            item = _PENDING.pop(approval_id, None)
    if not item:
        return None
    if str(item.user_id) != str(user_id):
        # Do not restore — treat as spent/invalid for safety
        return None
    if item.expires_at and time.time() > item.expires_at:
        return None
    if expected_digest and not hmac.compare_digest(item.payload_digest, expected_digest):
        return None
    return item


def reject_pending(approval_id: str, *, user_id: str) -> bool:
    item = take_pending(approval_id, user_id=user_id)
    return item is not None


def redis_required_ok() -> bool:
    return get_redis() is not None or _memory_allowed()
