"""Separate inference retries from tool/external side effects (Stage 7).

Provider fallback may re-run inference. It must NOT re-send payments, create PRs,
or repeat other external mutations. Aligns with TaskService idempotency_key /
side_effect_pending checkpoint patterns.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Awaitable, Callable


class ExecutionPhase(str, Enum):
    INFERENCE = "inference"
    TOOL = "tool"
    EXTERNAL = "external"


# Tools that mutate external systems — never re-execute on inference retry
EXTERNAL_SIDE_EFFECT_TOOLS = frozenset(
    {
        "create_pr",
        "github_create_pr",
        "github_issue",
        "send_payment",
        "stripe_charge",
        "calendar_create",
        "calendar_update",
        "telegram_notify",
        "email_send",
        "webhook_post",
        "ssh_run",
        "local_write",
        "local_run",
        "hub_file_write",
        "deploy",
        "merge_pr",
    }
)


def is_external_side_effect(tool_name: str) -> bool:
    name = (tool_name or "").lower().strip()
    if name in EXTERNAL_SIDE_EFFECT_TOOLS:
        return True
    # Heuristic prefixes for connector tools
    for prefix in ("payment_", "pr_", "deploy_", "email_", "calendar_write"):
        if name.startswith(prefix):
            return True
    return False


def idempotency_key_for(
    *,
    phase: ExecutionPhase | str,
    name: str,
    payload: dict[str, Any] | None = None,
    scope: str = "",
) -> str:
    phase_s = phase.value if isinstance(phase, ExecutionPhase) else str(phase)
    body = json.dumps(payload or {}, sort_keys=True, default=str, ensure_ascii=False)
    digest = hashlib.sha256(f"{scope}|{phase_s}|{name}|{body}".encode("utf-8")).hexdigest()[:32]
    return f"{phase_s}:{name}:{digest}"


ToolExecutor = Callable[[str, dict], Any] | Callable[[str, dict], Awaitable[Any]]


@dataclass
class SideEffectGuard:
    """Tracks completed external ops; wraps tool executors for safe provider fallback."""

    scope: str = ""
    completed: set[str] = field(default_factory=set)
    inference_attempts: int = 0
    skipped_replays: list[str] = field(default_factory=list)

    def begin_inference_attempt(self) -> int:
        self.inference_attempts += 1
        return self.inference_attempts

    def mark_done(self, key: str) -> None:
        self.completed.add(key)

    def already_done(self, key: str) -> bool:
        return key in self.completed

    def checkpoint_patch(self) -> dict[str, Any]:
        """Compatible with Task.checkpoint side_effect fields."""
        return {
            "side_effect_pending": False,
            "resume_safe": True,
            "side_effect_keys": sorted(self.completed),
            "inference_attempts": self.inference_attempts,
        }

    def wrap_tool_executor(self, executor: ToolExecutor) -> ToolExecutor:
        import asyncio
        import inspect

        guard = self

        async def _async_guarded(name: str, args: dict) -> Any:
            args = args if isinstance(args, dict) else {}
            if is_external_side_effect(name):
                key = idempotency_key_for(
                    phase=ExecutionPhase.EXTERNAL,
                    name=name,
                    payload=args,
                    scope=guard.scope,
                )
                if guard.already_done(key):
                    guard.skipped_replays.append(key)
                    return {
                        "ok": True,
                        "idempotent_replay": True,
                        "skipped": True,
                        "idempotency_key": key,
                    }
                if inspect.iscoroutinefunction(executor):
                    result = await executor(name, args)  # type: ignore[misc]
                else:
                    result = await asyncio.to_thread(executor, name, args)
                if isinstance(result, dict) and result.get("ok", True) and not result.get("error"):
                    if not result.get("needs_approval"):
                        guard.mark_done(key)
                if isinstance(result, dict):
                    result = {**result, "idempotency_key": key}
                return result
            # Non-external tools (reads) may re-run
            if inspect.iscoroutinefunction(executor):
                return await executor(name, args)  # type: ignore[misc]
            return await asyncio.to_thread(executor, name, args)

        _async_guarded.__aihub_side_effect_guard__ = True  # type: ignore[attr-defined]
        return _async_guarded  # type: ignore[return-value]
