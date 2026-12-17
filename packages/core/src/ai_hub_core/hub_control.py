"""Hub lockdown + in-flight request registry (abort / observe)."""

from __future__ import annotations

import asyncio
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass
class LockdownState:
    locked: bool = False
    by_user_id: str | None = None
    by_email: str | None = None
    reason: str = ""
    at: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "locked": self.locked,
            "by_user_id": self.by_user_id,
            "by_email": self.by_email,
            "reason": self.reason,
            "at": self.at,
        }


@dataclass
class ActiveRequest:
    id: str
    hub_id: str
    user_id: str
    email: str
    channel: str
    kind: str  # chat | voice | approve
    preview: str = ""
    started_at: float = field(default_factory=time.time)
    aborted: bool = False
    task: asyncio.Task | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "email": self.email,
            "channel": self.channel,
            "kind": self.kind,
            "preview": self.preview[:120],
            "started_at": self.started_at,
            "age_sec": round(time.time() - self.started_at, 1),
            "aborted": self.aborted,
        }


class HubControl:
    """Process-local control plane (API is a single replica in current deploy)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._lockdown = LockdownState()
        self._active: dict[str, ActiveRequest] = {}

    # ----- lockdown -----

    def lockdown_status(self) -> dict[str, Any]:
        with self._lock:
            return self._lockdown.to_dict()

    def is_locked(self) -> bool:
        with self._lock:
            return self._lockdown.locked

    def lock(self, *, user_id: str, email: str, reason: str = "") -> dict[str, Any]:
        with self._lock:
            self._lockdown = LockdownState(
                locked=True,
                by_user_id=str(user_id),
                by_email=email,
                reason=(reason or "").strip()[:300],
                at=time.time(),
            )
            return self._lockdown.to_dict()

    def unlock(self, *, user_id: str) -> dict[str, Any]:
        """Only the owner who locked (or same user_id) may unlock."""
        with self._lock:
            if not self._lockdown.locked:
                return self._lockdown.to_dict()
            if str(self._lockdown.by_user_id) != str(user_id):
                raise PermissionError(
                    f"Unlock only from the account that locked "
                    f"({self._lockdown.by_email or self._lockdown.by_user_id})"
                )
            self._lockdown = LockdownState()
            return self._lockdown.to_dict()

    def force_unlock_owner(self, *, user_id: str, email: str) -> dict[str, Any]:
        """Owner role escape hatch if locker account is unavailable — still audited by caller."""
        with self._lock:
            self._lockdown = LockdownState()
            return {
                **self._lockdown.to_dict(),
                "forced_by": email,
                "forced_user_id": str(user_id),
            }

    # ----- active requests -----

    def start(
        self,
        *,
        hub_id: str,
        user_id: str,
        email: str,
        channel: str,
        kind: str,
        preview: str = "",
    ) -> ActiveRequest:
        req = ActiveRequest(
            id=uuid.uuid4().hex[:10],
            hub_id=hub_id,
            user_id=str(user_id),
            email=email,
            channel=channel,
            kind=kind,
            preview=(preview or "").replace("\n", " ")[:200],
        )
        try:
            req.task = asyncio.current_task()
        except RuntimeError:
            req.task = None
        with self._lock:
            self._active[req.id] = req
        return req

    def finish(self, request_id: str) -> None:
        with self._lock:
            self._active.pop(request_id, None)

    def list_active(self, *, hub_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._active.values())
        if hub_id:
            items = [x for x in items if x.hub_id == hub_id]
        items.sort(key=lambda x: x.started_at)
        return [x.to_dict() for x in items]

    def get(self, request_id: str) -> ActiveRequest | None:
        with self._lock:
            return self._active.get(request_id)

    def is_aborted(self, request_id: str) -> bool:
        with self._lock:
            req = self._active.get(request_id)
            return bool(req and req.aborted)

    def abort(self, request_id: str) -> dict[str, Any]:
        with self._lock:
            req = self._active.get(request_id)
            if not req:
                return {"ok": False, "error": "not_found", "id": request_id}
            req.aborted = True
            task = req.task
            info = req.to_dict()
        if task and not task.done():
            task.cancel()
        return {"ok": True, "aborted": info}

    def abort_all(self, *, hub_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            ids = [
                rid
                for rid, req in self._active.items()
                if hub_id is None or req.hub_id == hub_id
            ]
        results = [self.abort(rid) for rid in ids]
        return {"ok": True, "count": len(results), "results": results}


# Singleton for the API process
HUB_CONTROL = HubControl()
