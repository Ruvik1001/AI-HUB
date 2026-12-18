"""Canonical durable job state machine (Postgres = source of truth)."""

from __future__ import annotations

from enum import Enum


class TaskStatus(str, Enum):
    PENDING = "pending"
    QUEUED = "queued"
    SCHEDULED = "scheduled"  # delayed retry / cron — next_run_at in future
    RUNNING = "running"
    WAITING_CONFIRMATION = "waiting_confirmation"
    WAITING_APPROVAL = "waiting_approval"
    PAUSED = "paused"
    RETRY = "retry"  # engine; UI may show "retrying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    DEAD_LETTER = "dead_letter"


TERMINAL = frozenset(
    {
        TaskStatus.COMPLETED.value,
        TaskStatus.FAILED.value,
        TaskStatus.CANCELLED.value,
        TaskStatus.EXPIRED.value,
        TaskStatus.DEAD_LETTER.value,
    }
)

CLAIMABLE = frozenset(
    {
        TaskStatus.QUEUED.value,
        TaskStatus.SCHEDULED.value,
        TaskStatus.RETRY.value,
        TaskStatus.PENDING.value,
        TaskStatus.RUNNING.value,  # only with expired lease
    }
)

# Allowed transitions (from → to). Soft cancel request is a flag, not always a transition.
ALLOWED: dict[str, frozenset[str]] = {
    TaskStatus.PENDING.value: frozenset(
        {
            TaskStatus.QUEUED.value,
            TaskStatus.RUNNING.value,  # claim may skip explicit queue in inline/dev
            TaskStatus.WAITING_CONFIRMATION.value,
            TaskStatus.CANCELLED.value,
            TaskStatus.EXPIRED.value,
        }
    ),
    TaskStatus.WAITING_CONFIRMATION.value: frozenset(
        {TaskStatus.QUEUED.value, TaskStatus.CANCELLED.value, TaskStatus.EXPIRED.value}
    ),
    TaskStatus.WAITING_APPROVAL.value: frozenset(
        {TaskStatus.QUEUED.value, TaskStatus.CANCELLED.value, TaskStatus.PAUSED.value}
    ),
    TaskStatus.QUEUED.value: frozenset(
        {
            TaskStatus.RUNNING.value,
            TaskStatus.SCHEDULED.value,
            TaskStatus.CANCELLED.value,
            TaskStatus.EXPIRED.value,
            TaskStatus.PAUSED.value,
            TaskStatus.DEAD_LETTER.value,  # max_attempts exceeded at claim
            TaskStatus.FAILED.value,
        }
    ),
    TaskStatus.SCHEDULED.value: frozenset(
        {
            TaskStatus.QUEUED.value,
            TaskStatus.RUNNING.value,
            TaskStatus.CANCELLED.value,
            TaskStatus.EXPIRED.value,
            TaskStatus.DEAD_LETTER.value,
        }
    ),
    TaskStatus.RUNNING.value: frozenset(
        {
            TaskStatus.COMPLETED.value,
            TaskStatus.FAILED.value,
            TaskStatus.RETRY.value,
            TaskStatus.SCHEDULED.value,
            TaskStatus.CANCELLED.value,
            TaskStatus.WAITING_APPROVAL.value,
            TaskStatus.PAUSED.value,
            TaskStatus.DEAD_LETTER.value,
            TaskStatus.EXPIRED.value,
        }
    ),
    TaskStatus.RETRY.value: frozenset(
        {
            TaskStatus.QUEUED.value,
            TaskStatus.SCHEDULED.value,
            TaskStatus.RUNNING.value,
            TaskStatus.FAILED.value,
            TaskStatus.DEAD_LETTER.value,
            TaskStatus.CANCELLED.value,
            TaskStatus.EXPIRED.value,
        }
    ),
    TaskStatus.PAUSED.value: frozenset(
        {TaskStatus.QUEUED.value, TaskStatus.CANCELLED.value, TaskStatus.EXPIRED.value}
    ),
    TaskStatus.COMPLETED.value: frozenset(),
    TaskStatus.FAILED.value: frozenset({TaskStatus.QUEUED.value}),  # manual reopen
    TaskStatus.CANCELLED.value: frozenset(),
    TaskStatus.EXPIRED.value: frozenset(),
    TaskStatus.DEAD_LETTER.value: frozenset({TaskStatus.QUEUED.value}),  # operator replay
}


def can_transition(current: str, new: str) -> bool:
    if current == new:
        return True
    return new in ALLOWED.get(current, frozenset())


def assert_transition(current: str, new: str) -> None:
    if not can_transition(current, new):
        raise ValueError(f"invalid_transition:{current}->{new}")
