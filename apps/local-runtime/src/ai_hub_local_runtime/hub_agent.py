"""Outbound Hub Device Gateway agent — Runtime initiates HTTPS; no inbound internet.

Does not execute tools/shell from Hub inference leases (tools_forbidden).
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx

from ai_hub_local_runtime.adapters.base import InferenceAdapter
from ai_hub_local_runtime.version import RUNTIME_VERSION

log = logging.getLogger("ai_hub_local_runtime.hub_agent")


@dataclass
class HubAgentConfig:
    hub_base_url: str
    device_token: str
    poll_interval_sec: float = 2.0
    max_backoff_sec: float = 60.0
    enabled: bool = True


class HubOutboundAgent:
    """Long-poll claim → local inference → result POST. Reconnect with backoff."""

    def __init__(
        self,
        cfg: HubAgentConfig,
        adapter: InferenceAdapter,
        *,
        load_provider: Any | None = None,
    ) -> None:
        self.cfg = cfg
        self.adapter = adapter
        self.load_provider = load_provider
        self._stop = asyncio.Event()
        self._backoff = cfg.poll_interval_sec
        self._task: asyncio.Task | None = None

    def start_background(self) -> None:
        if not self.cfg.enabled or not self.cfg.hub_base_url or not self.cfg.device_token:
            return
        if self._task and not self._task.done():
            return
        self._stop.clear()
        self._task = asyncio.create_task(self._loop(), name="hub-outbound-agent")

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=5)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._task.cancel()

    async def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                await self._heartbeat()
                claimed = await self._claim()
                if claimed:
                    self._backoff = self.cfg.poll_interval_sec
                    await self._run_lease(claimed)
                else:
                    await asyncio.sleep(self.cfg.poll_interval_sec)
            except asyncio.CancelledError:
                break
            except Exception as exc:  # noqa: BLE001
                log.warning("hub_agent_error err=%s backoff=%.1f", type(exc).__name__, self._backoff)
                await asyncio.sleep(self._backoff)
                self._backoff = min(self.cfg.max_backoff_sec, self._backoff * 2)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.cfg.device_token}",
            "X-Device-Token": self.cfg.device_token,
            "Content-Type": "application/json",
        }

    def _load_snapshot(self) -> dict[str, Any]:
        if self.load_provider:
            try:
                return dict(self.load_provider() or {})
            except Exception:  # noqa: BLE001
                return {}
        return {}

    async def _heartbeat(self) -> None:
        url = f"{self.cfg.hub_base_url.rstrip('/')}/api/v1/devices/runtime/heartbeat"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                url,
                headers=self._headers(),
                json={
                    "runtime_version": RUNTIME_VERSION,
                    "load": self._load_snapshot(),
                    "nonce": uuid.uuid4().hex,
                },
            )
            resp.raise_for_status()

    async def _claim(self) -> dict[str, Any] | None:
        url = f"{self.cfg.hub_base_url.rstrip('/')}/api/v1/devices/jobs/claim"
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                url,
                headers=self._headers(),
                json={
                    "runtime_version": RUNTIME_VERSION,
                    "load": self._load_snapshot(),
                    "nonce": uuid.uuid4().hex,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        job = data.get("job")
        return job if isinstance(job, dict) else None

    async def _run_lease(self, offer: dict[str, Any]) -> None:
        lease_id = str(offer.get("lease_id") or "")
        fencing = int(offer.get("fencing_token") or 0)
        payload = offer.get("payload") if isinstance(offer.get("payload"), dict) else {}
        # Hard gate: never run tools/shell from Hub lease
        if not payload.get("tools_forbidden", True) or not payload.get("shell_forbidden", True):
            await self._reject(lease_id, "tools_not_allowed_on_device")
            return
        await self._accept(lease_id)
        messages = list(payload.get("messages") or [])
        try:
            # Inference only — adapter chat; no tool_executor
            from ai_hub_llm.inference.provider import ChatMessage, GenerateRequest

            req = GenerateRequest(
                messages=[
                    ChatMessage(role=str(m.get("role") or "user"), content=str(m.get("content") or ""))
                    for m in messages
                ],
                model_ref=str(payload.get("model_hint") or "") or None,
                max_tokens=payload.get("max_tokens"),
                temperature=payload.get("temperature"),
                tools=None,  # never pass tools to device inference
            )
            out = await self.adapter.generate(req)
            content = getattr(out, "content", None) or str(out)
            await self._lease_hb(lease_id)
            await self._result(
                lease_id,
                fencing_token=fencing,
                result={"content": content, "executor": "device", "tools_executed": False},
            )
        except Exception as exc:  # noqa: BLE001
            await self._result(
                lease_id,
                fencing_token=fencing,
                result={"error": type(exc).__name__, "content": "", "tools_executed": False},
            )

    async def _accept(self, lease_id: str) -> None:
        url = f"{self.cfg.hub_base_url.rstrip('/')}/api/v1/devices/jobs/lease/{lease_id}/accept"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, headers=self._headers(), json={})
            resp.raise_for_status()

    async def _reject(self, lease_id: str, reason: str) -> None:
        url = f"{self.cfg.hub_base_url.rstrip('/')}/api/v1/devices/jobs/lease/{lease_id}/reject"
        async with httpx.AsyncClient(timeout=30.0) as client:
            await client.post(url, headers=self._headers(), json={"reason": reason})

    async def _lease_hb(self, lease_id: str) -> None:
        url = f"{self.cfg.hub_base_url.rstrip('/')}/api/v1/devices/jobs/lease/{lease_id}/heartbeat"
        async with httpx.AsyncClient(timeout=30.0) as client:
            await client.post(url, headers=self._headers(), json={})

    async def _result(self, lease_id: str, *, fencing_token: int, result: dict[str, Any]) -> None:
        url = f"{self.cfg.hub_base_url.rstrip('/')}/api/v1/devices/jobs/lease/{lease_id}/result"
        idem = f"{lease_id}:{fencing_token}:{uuid.uuid4().hex[:8]}"
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                url,
                headers=self._headers(),
                json={
                    "fencing_token": fencing_token,
                    "idempotency_key": idem,
                    "result": result,
                },
            )
            resp.raise_for_status()
