"""Pending approval gate for potentially destructive Operator actions."""

from __future__ import annotations

import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Any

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

# Always refuse (never offer approval) — catastrophic.
_HARD_BAN = re.compile(r"(?ix)\brm\s+-rf\s+/(?:\s|$)|mkfs\.|dd\s+if=.*of=/dev/")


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


_LOCK = threading.Lock()
_PENDING: dict[str, PendingApproval] = {}
_TTL_SEC = 15 * 60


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
) -> PendingApproval:
    with _LOCK:
        _purge_expired()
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
        _PENDING[item.id] = item
        return item


def get_pending(approval_id: str) -> PendingApproval | None:
    with _LOCK:
        _purge_expired()
        return _PENDING.get(approval_id)


def take_pending(approval_id: str, *, user_id: str) -> PendingApproval | None:
    with _LOCK:
        _purge_expired()
        item = _PENDING.get(approval_id)
        if not item:
            return None
        if str(item.user_id) != str(user_id):
            return None
        return _PENDING.pop(approval_id)


def reject_pending(approval_id: str, *, user_id: str) -> bool:
    with _LOCK:
        _purge_expired()
        item = _PENDING.get(approval_id)
        if not item or str(item.user_id) != str(user_id):
            return False
        _PENDING.pop(approval_id, None)
        return True
