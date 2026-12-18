"""Reusable MCP Client sessions — avoid process-per-call when safe.

Each pooled session is owned by a dedicated asyncio Task so anyio cancel scopes
stay single-task (required by the MCP Python SDK). Callers submit work via a
queue; STDIO sandbox cleanup runs only when the owner task exits.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, TypeVar

from ai_hub_mcp_manager.errors import McpRuntimeError
from ai_hub_mcp_manager.runtime.cache import discovery_fingerprint

log = logging.getLogger(__name__)

T = TypeVar("T")
OpenSessionFn = Callable[[], Awaitable["OpenedSession"]]
ClientFn = Callable[[Any], Awaitable[T]]


@dataclass
class OpenedSession:
    """Transport + Client context manager + optional cleanup."""

    client_cm: Any
    cleanup: Callable[[], None] | None = None
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class PoolMetrics:
    opens: int = 0
    reuses: int = 0
    closes: int = 0
    evictions: int = 0
    ping_ok: int = 0
    ping_fail: int = 0
    errors: int = 0

    def snapshot(self) -> dict[str, int]:
        return {
            "opens": self.opens,
            "reuses": self.reuses,
            "closes": self.closes,
            "evictions": self.evictions,
            "ping_ok": self.ping_ok,
            "ping_fail": self.ping_fail,
            "errors": self.errors,
            "active": -1,
        }


@dataclass
class PooledSession:
    key: str
    fingerprint: str
    transport: str
    queue: asyncio.Queue
    owner: asyncio.Task
    created_at: float
    last_used: float
    meta: dict[str, Any] = field(default_factory=dict)
    use_count: int = 0
    broken: bool = False
    _ready: asyncio.Event = field(default_factory=asyncio.Event)
    _closed: asyncio.Event = field(default_factory=asyncio.Event)


async def _owner_loop(
    opened: OpenedSession,
    queue: asyncio.Queue,
    ready: asyncio.Event,
    closed: asyncio.Event,
) -> None:
    try:
        async with opened.client_cm as client:
            ready.set()
            while True:
                item = await queue.get()
                if item is None:
                    break
                fut, fn = item
                try:
                    result = await fn(client)
                except BaseException as exc:  # noqa: BLE001 — forward to waiter
                    if not fut.done():
                        fut.set_exception(exc)
                else:
                    if not fut.done():
                        fut.set_result(result)
    except BaseException as exc:  # noqa: BLE001
        ready.set()  # unblock waiters even on open failure
        # Drain pending waiters
        while True:
            try:
                item = queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            if item is None:
                break
            fut, _fn = item
            if not fut.done():
                fut.set_exception(exc)
        raise
    finally:
        if opened.cleanup:
            try:
                opened.cleanup()
            except Exception as exc:  # noqa: BLE001
                log.warning("mcp_session_cleanup_error", extra={"error": type(exc).__name__})
        closed.set()


class SessionPool:
    """Bounded process-local MCP session pool with per-session owner tasks."""

    def __init__(
        self,
        *,
        max_sessions: int = 32,
        idle_ttl_seconds: float = 300.0,
        ping_before_reuse: bool = False,
    ):
        self.max_sessions = max(1, int(max_sessions))
        self.idle_ttl_seconds = max(5.0, float(idle_ttl_seconds))
        self.ping_before_reuse = bool(ping_before_reuse)
        self._sessions: dict[str, PooledSession] = {}
        self._guard = asyncio.Lock()
        self.metrics = PoolMetrics()

    def metrics_snapshot(self) -> dict[str, int]:
        snap = self.metrics.snapshot()
        snap["active"] = len(self._sessions)
        return snap

    async def acquire(
        self,
        *,
        key: str,
        fingerprint: str,
        transport: str,
        open_fn: OpenSessionFn,
    ) -> PooledSession:
        if not key:
            raise McpRuntimeError("mcp_session_key_missing", "session pool requires a pool key")

        async with self._guard:
            await self._evict_idle_unlocked(now=time.monotonic())
            existing = self._sessions.get(key)
            if existing is not None:
                if (
                    existing.fingerprint != fingerprint
                    or existing.broken
                    or existing.owner.done()
                ):
                    await self._close_unlocked(key, reason="fingerprint_or_broken")
                else:
                    existing.last_used = time.monotonic()
                    existing.use_count += 1
                    self.metrics.reuses += 1
                    return existing

            while len(self._sessions) >= self.max_sessions:
                victim = min(self._sessions.values(), key=lambda s: s.last_used)
                await self._close_unlocked(victim.key, reason="capacity")
                self.metrics.evictions += 1

        opened = await open_fn()
        queue: asyncio.Queue = asyncio.Queue()
        ready = asyncio.Event()
        closed = asyncio.Event()
        owner = asyncio.create_task(
            _owner_loop(opened, queue, ready, closed),
            name=f"mcp-session:{key}",
        )
        # Wait until client is connected (or owner failed).
        await ready.wait()
        if owner.done():
            exc = owner.exception()
            if opened.cleanup:
                try:
                    opened.cleanup()
                except Exception:  # noqa: BLE001
                    pass
            if exc:
                raise exc
            raise McpRuntimeError("mcp_session_open_failed", "session owner exited during open")

        session = PooledSession(
            key=key,
            fingerprint=fingerprint,
            transport=transport,
            queue=queue,
            owner=owner,
            created_at=time.monotonic(),
            last_used=time.monotonic(),
            meta=dict(opened.meta or {}),
            use_count=1,
            _ready=ready,
            _closed=closed,
        )

        async with self._guard:
            raced = self._sessions.get(key)
            if raced is not None and raced.fingerprint == fingerprint and not raced.broken and not raced.owner.done():
                # Prefer existing; shut down our new owner.
                await queue.put(None)
                try:
                    await asyncio.wait_for(owner, timeout=5.0)
                except (TimeoutError, Exception):  # noqa: BLE001
                    owner.cancel()
                raced.last_used = time.monotonic()
                raced.use_count += 1
                self.metrics.reuses += 1
                return raced
            if raced is not None:
                await self._close_unlocked(key, reason="replace")
            self._sessions[key] = session
            self.metrics.opens += 1
            log.info(
                "mcp_session_opened",
                extra={"pool_key": key, "transport": transport, "fingerprint": fingerprint},
            )
            return session

    async def run(self, session: PooledSession, fn: ClientFn[T]) -> T:
        """Execute ``fn(client)`` on the session owner task."""
        if session.broken or session.owner.done():
            raise McpRuntimeError(
                "mcp_session_unhealthy",
                "pooled MCP session is closed",
                retryable=True,
            )
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        await session.queue.put((fut, fn))
        session.last_used = time.monotonic()
        try:
            return await fut
        except Exception:
            session.broken = True
            self.metrics.errors += 1
            raise

    async def mark_broken(self, key: str) -> None:
        async with self._guard:
            sess = self._sessions.get(key)
            if sess:
                sess.broken = True
                self.metrics.errors += 1

    async def release(self, session: PooledSession, *, close: bool = False) -> None:
        session.last_used = time.monotonic()
        if close or session.broken:
            await self.invalidate(session.key)

    async def invalidate(self, key: str) -> None:
        async with self._guard:
            await self._close_unlocked(key, reason="invalidate")

    async def invalidate_prefix(self, prefix: str) -> int:
        async with self._guard:
            keys = [k for k in self._sessions if k.startswith(prefix)]
            for k in keys:
                await self._close_unlocked(k, reason="prefix")
            return len(keys)

    async def shutdown_all(self) -> int:
        async with self._guard:
            keys = list(self._sessions)
            for k in keys:
                await self._close_unlocked(k, reason="shutdown")
            return len(keys)

    async def ping(self, session: PooledSession) -> bool:
        """Optional legacy health probe (modern MCP removed ping)."""
        if not self.ping_before_reuse:
            return True

        async def _ping(client: Any) -> bool:
            await client.send_ping()
            return True

        try:
            await asyncio.wait_for(self.run(session, _ping), timeout=5.0)
            self.metrics.ping_ok += 1
            return True
        except Exception as exc:  # noqa: BLE001
            self.metrics.ping_fail += 1
            msg = str(exc).lower()
            if "deprecat" in msg or "removed" in msg or "legacy" in msg:
                return True
            session.broken = True
            log.warning(
                "mcp_session_ping_failed",
                extra={"pool_key": session.key, "error": type(exc).__name__},
            )
            return False

    async def ensure_healthy(self, session: PooledSession) -> PooledSession:
        if not self.ping_before_reuse or session.use_count <= 1:
            return session
        ok = await self.ping(session)
        if not ok:
            raise McpRuntimeError(
                "mcp_session_unhealthy",
                "pooled MCP session failed ping; reconnect required",
                retryable=True,
            )
        return session

    async def _evict_idle_unlocked(self, *, now: float) -> None:
        stale = [
            s.key
            for s in self._sessions.values()
            if (now - s.last_used) > self.idle_ttl_seconds
        ]
        for key in stale:
            await self._close_unlocked(key, reason="idle")
            self.metrics.evictions += 1

    async def _close_unlocked(self, key: str, *, reason: str) -> None:
        sess = self._sessions.pop(key, None)
        if not sess:
            return
        try:
            await sess.queue.put(None)
            await asyncio.wait_for(sess.owner, timeout=8.0)
        except TimeoutError:
            sess.owner.cancel()
            try:
                await sess.owner
            except Exception:  # noqa: BLE001
                pass
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "mcp_session_close_error",
                extra={"pool_key": key, "error": type(exc).__name__, "reason": reason},
            )
            if not sess.owner.done():
                sess.owner.cancel()
        self.metrics.closes += 1
        log.info("mcp_session_closed", extra={"pool_key": key, "reason": reason})


_POOL: SessionPool | None = None


def get_session_pool() -> SessionPool:
    global _POOL
    if _POOL is None:
        _POOL = SessionPool()
    return _POOL


def reset_session_pool_for_tests() -> SessionPool:
    """Replace the process pool (tests only). Does not await close of old sessions."""
    global _POOL
    _POOL = SessionPool()
    return _POOL


async def shutdown_session_pool() -> int:
    pool = get_session_pool()
    return await pool.shutdown_all()


def pool_key(*, hub_id: str, server_id: str) -> str:
    return f"{hub_id}:{server_id}"


def session_reuse_enabled(config: dict[str, Any] | None) -> bool:
    cfg = config or {}
    if "session_reuse" in cfg:
        return bool(cfg["session_reuse"])
    if cfg.get("_force_new_session"):
        return False
    return True


def resolve_pool_key(config: dict[str, Any] | None, transport: str) -> str | None:
    cfg = config or {}
    explicit = cfg.get("_pool_key")
    if explicit:
        return str(explicit)
    audit = cfg.get("_sandbox_audit") if isinstance(cfg.get("_sandbox_audit"), dict) else {}
    hub = audit.get("hub_id")
    sid = audit.get("server_id")
    if hub and sid:
        return pool_key(hub_id=str(hub), server_id=str(sid))
    if (transport or "").lower() in {"memory", "fixture", "inprocess"}:
        return f"memory:{discovery_fingerprint(cfg, transport)}"
    return None
