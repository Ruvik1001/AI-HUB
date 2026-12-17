"""Hub lockdown + in-flight request registry (abort / observe).

Lockdown and abort flags persist in Redis when available; active request
handles stay process-local (needed for asyncio.Task.cancel).
"""

from __future__ import annotations

import asyncio
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from ai_hub_core.redis_store import (
    redis_delete,
    redis_get_json,
    redis_has_flag,
    redis_set_flag,
    redis_set_json,
)


@dataclass
class LockdownState:
    locked: bool = False
    by_user_id: str | None = None
    by_email: str | None = None
    reason: str = ""
    at: float | None = None
    hub_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "locked": self.locked,
            "by_user_id": self.by_user_id,
            "by_email": self.by_email,
            "reason": self.reason,
            "at": self.at,
            "hub_id": self.hub_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LockdownState:
        return cls(
            locked=bool(data.get("locked")),
            by_user_id=data.get("by_user_id"),
            by_email=data.get("by_email"),
            reason=str(data.get("reason") or ""),
            at=data.get("at"),
            hub_id=data.get("hub_id"),
        )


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


def _lockdown_key(hub_id: str) -> str:
    return f"aihub:lockdown:{hub_id or 'default'}"


def _abort_key(request_id: str) -> str:
    return f"aihub:abort:{request_id}"


class HubControl:
    """Control plane: durable lockdown/abort flags + local active registry."""

    def __init__(self, *, hub_id: str | None = None) -> None:
        self._lock = threading.RLock()
        self._default_hub_id = hub_id or ""
        self._lockdown = LockdownState()
        self._active: dict[str, ActiveRequest] = {}

    def _hub(self, hub_id: str | None = None) -> str:
        return hub_id or self._default_hub_id or "default"

    def _load_lockdown(self, hub_id: str | None = None) -> LockdownState:
        key = _lockdown_key(self._hub(hub_id))
        data = redis_get_json(key)
        if data:
            state = LockdownState.from_dict(data)
            with self._lock:
                self._lockdown = state
            return state
        with self._lock:
            return self._lockdown

    def _save_lockdown(self, state: LockdownState) -> None:
        with self._lock:
            self._lockdown = state
        if state.locked:
            redis_set_json(_lockdown_key(self._hub(state.hub_id)), state.to_dict())
        else:
            redis_delete(_lockdown_key(self._hub(state.hub_id)))

    # ----- lockdown -----

    def lockdown_status(self, *, hub_id: str | None = None) -> dict[str, Any]:
        return self._load_lockdown(hub_id).to_dict()

    def is_locked(self, *, hub_id: str | None = None) -> bool:
        return self._load_lockdown(hub_id).locked

    def lock(
        self,
        *,
        user_id: str,
        email: str,
        reason: str = "",
        hub_id: str | None = None,
    ) -> dict[str, Any]:
        state = LockdownState(
            locked=True,
            by_user_id=str(user_id),
            by_email=email,
            reason=(reason or "").strip()[:300],
            at=time.time(),
            hub_id=self._hub(hub_id),
        )
        self._save_lockdown(state)
        return state.to_dict()

    def unlock(self, *, user_id: str, hub_id: str | None = None) -> dict[str, Any]:
        """Only the owner who locked (or same user_id) may unlock."""
        state = self._load_lockdown(hub_id)
        if not state.locked:
            return state.to_dict()
        if str(state.by_user_id) != str(user_id):
            raise PermissionError(
                f"Unlock only from the account that locked "
                f"({state.by_email or state.by_user_id})"
            )
        cleared = LockdownState(hub_id=self._hub(hub_id))
        self._save_lockdown(cleared)
        return cleared.to_dict()

    def force_unlock_owner(
        self, *, user_id: str, email: str, hub_id: str | None = None
    ) -> dict[str, Any]:
        """Owner role escape hatch if locker account is unavailable — still audited by caller."""
        cleared = LockdownState(hub_id=self._hub(hub_id))
        self._save_lockdown(cleared)
        return {
            **cleared.to_dict(),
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
        redis_delete(_abort_key(request_id))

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
            if req and req.aborted:
                return True
        flag = redis_has_flag(_abort_key(request_id))
        if flag is True:
            with self._lock:
                req = self._active.get(request_id)
                if req:
                    req.aborted = True
            return True
        return False

    def abort(self, request_id: str) -> dict[str, Any]:
        with self._lock:
            req = self._active.get(request_id)
            if not req:
                # Persist flag anyway so device poll / other replica can stop.
                redis_set_flag(_abort_key(request_id), ttl_sec=3600)
                return {"ok": False, "error": "not_found", "id": request_id}
            req.aborted = True
            task = req.task
            info = req.to_dict()
        redis_set_flag(_abort_key(request_id), ttl_sec=3600)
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
