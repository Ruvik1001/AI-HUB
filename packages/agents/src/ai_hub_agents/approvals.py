"""Pending approval gate for potentially destructive Operator actions.

Dangerous approvals are **fail-closed**: Redis (durable store) is required.
Memory is only used when AIHUB_APPROVALS_MEMORY=1 (tests/dev).
"""

from __future__ import annotations

import os
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from ai_hub_core.redis_store import get_redis, redis_delete, redis_get_json, redis_set_json

# Destructive / mutating patterns — require explicit user approval.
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
    meta: dict[str, Any] = field(default_factory=dict)

    def to_public(self) -> dict[str, Any]:
        return {
            "approval_id": self.id,
            "tool": self.tool,
            "host": self.host,
            "command": self.command,
            "created_at": self.created_at,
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
            meta=dict(data.get("meta") or {}),
        )


_LOCK = threading.Lock()
_PENDING: dict[str, PendingApproval] = {}
_TTL_SEC = 15 * 60


def _memory_allowed() -> bool:
    return os.getenv("AIHUB_APPROVALS_MEMORY", "").strip() in {"1", "true", "yes"}


def _redis_key(approval_id: str) -> str:
    return f"aihub:approval:{approval_id}"


def is_hard_banned(command: str) -> bool:
    return bool(_HARD_BAN.search(command or ""))


def is_dangerous_command(command: str) -> bool:
    cmd = command or ""
    if is_hard_banned(cmd):
        return True
    return bool(_DANGEROUS.search(cmd))


def _purge_expired() -> None:
    now = time.time()
    dead = [k for k, v in _PENDING.items() if now - v.created_at > _TTL_SEC]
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
    item = PendingApproval(
        id=secrets.token_hex(4),
        user_id=str(user_id),
        hub_id=hub_id,
        tool=tool,
        host=host,
        command=command,
        channel=channel,
        meta=meta or {},
    )
    stored = redis_set_json(_redis_key(item.id), item.to_dict(), ttl_sec=_TTL_SEC)
    if stored:
        with _LOCK:
            _PENDING[item.id] = item
        return item
    if require_durable and not _memory_allowed():
        raise ApprovalStoreUnavailable(
            "Durable approval store (Redis) unavailable; refusing dangerous operation"
        )
    if not _memory_allowed() and require_durable:
        raise ApprovalStoreUnavailable("Approval store unavailable")
    with _LOCK:
        _purge_expired()
        _PENDING[item.id] = item
    return item


def get_pending(approval_id: str) -> PendingApproval | None:
    data = redis_get_json(_redis_key(approval_id))
    if data:
        item = PendingApproval.from_dict(data)
        if time.time() - item.created_at > _TTL_SEC:
            redis_delete(_redis_key(approval_id))
            return None
        with _LOCK:
            _PENDING[item.id] = item
        return item
    if not _memory_allowed() and get_redis() is None:
        return None
    with _LOCK:
        _purge_expired()
        return _PENDING.get(approval_id)


def take_pending(approval_id: str, *, user_id: str) -> PendingApproval | None:
    item = get_pending(approval_id)
    if not item or str(item.user_id) != str(user_id):
        return None
    redis_delete(_redis_key(approval_id))
    with _LOCK:
        _PENDING.pop(approval_id, None)
    return item


def reject_pending(approval_id: str, *, user_id: str) -> bool:
    item = get_pending(approval_id)
    if not item or str(item.user_id) != str(user_id):
        return False
    redis_delete(_redis_key(approval_id))
    with _LOCK:
        _PENDING.pop(approval_id, None)
    return True
