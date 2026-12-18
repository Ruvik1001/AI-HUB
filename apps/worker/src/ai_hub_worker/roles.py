"""Worker process roles — same image, filtered ARQ function sets.

Business logic stays in ai_hub_tasks / handlers; this module only selects entrypoints.
See docs/architecture/PROCESS_ENTRYPOINTS.md.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Callable, Sequence

# Role → which top-level ARQ functions + whether cron recovery runs
ROLE_ALL = "all"
ROLE_AGENT = "agent"
ROLE_ARTIFACT = "artifact"
ROLE_INTEGRATIONS = "integrations"
ROLE_SCHEDULER = "scheduler"
ROLE_TOOLS = "tools"  # tool/MCP-heavy jobs; still same image until Stage-2 isolation
ROLE_CODING = "coding"  # coding sandbox / draft-PR — may mount Docker; never on API

KNOWN_ROLES = frozenset(
    {
        ROLE_ALL,
        ROLE_AGENT,
        ROLE_ARTIFACT,
        ROLE_INTEGRATIONS,
        ROLE_SCHEDULER,
        ROLE_TOOLS,
        ROLE_CODING,
    }
)


@dataclass(frozen=True)
class WorkerRoleConfig:
    name: str
    functions: tuple[str, ...]
    enable_cron: bool
    description: str


ROLE_CONFIGS: dict[str, WorkerRoleConfig] = {
    ROLE_ALL: WorkerRoleConfig(
        name=ROLE_ALL,
        functions=("run_task", "extract_memory", "recover_stale_tasks"),
        enable_cron=True,
        description="Default: all job types (dev / single-node)",
    ),
    ROLE_AGENT: WorkerRoleConfig(
        name=ROLE_AGENT,
        functions=("run_task", "extract_memory"),
        enable_cron=False,
        description="Agent / model / tool orchestration jobs (handler filter optional)",
    ),
    ROLE_ARTIFACT: WorkerRoleConfig(
        name=ROLE_ARTIFACT,
        functions=("run_task",),
        enable_cron=False,
        description="Artifact render/QA jobs — scale CPU/RAM independently",
    ),
    ROLE_INTEGRATIONS: WorkerRoleConfig(
        name=ROLE_INTEGRATIONS,
        functions=("run_task",),
        enable_cron=False,
        description="Webhook/sync connector jobs",
    ),
    ROLE_SCHEDULER: WorkerRoleConfig(
        name=ROLE_SCHEDULER,
        functions=("recover_stale_tasks",),
        enable_cron=True,
        description="Outbox dispatch, lease recovery, fair nudge",
    ),
    ROLE_TOOLS: WorkerRoleConfig(
        name=ROLE_TOOLS,
        functions=("run_task",),
        enable_cron=False,
        description="Native/MCP tool execution jobs (logical tool gateway)",
    ),
    ROLE_CODING: WorkerRoleConfig(
        name=ROLE_CODING,
        functions=("run_task",),
        enable_cron=False,
        description="Coding sandbox / github_issue_draft_pr — isolate Docker socket from API",
    ),
}

# Optional handler-name prefixes when AIHUB_WORKER_HANDLER_PREFIX is set
ROLE_HANDLER_PREFIXES: dict[str, tuple[str, ...]] = {
    ROLE_ARTIFACT: ("artifact.", "render.", "qa."),
    ROLE_INTEGRATIONS: ("integration.", "webhook.", "sync."),
    ROLE_AGENT: ("agent.", "chat.", "memory."),
    ROLE_TOOLS: ("mcp.", "tool.", "ssh.", "local."),
    ROLE_CODING: ("github_", "coding.", "sandbox."),
}


def resolve_role(raw: str | None = None) -> str:
    name = (raw or os.getenv("AIHUB_WORKER_ROLE") or ROLE_ALL).strip().lower()
    if name not in KNOWN_ROLES:
        raise ValueError(f"Unknown AIHUB_WORKER_ROLE={name!r}; expected one of {sorted(KNOWN_ROLES)}")
    return name


def select_functions(
    all_functions: Sequence[Callable[..., Any]],
    *,
    role: str | None = None,
) -> list[Callable[..., Any]]:
    cfg = ROLE_CONFIGS[resolve_role(role)]
    by_name = {fn.__name__: fn for fn in all_functions}
    missing = [n for n in cfg.functions if n not in by_name]
    if missing:
        raise RuntimeError(f"Worker role {cfg.name}: missing functions {missing}")
    return [by_name[n] for n in cfg.functions]


def cron_enabled(*, role: str | None = None) -> bool:
    return ROLE_CONFIGS[resolve_role(role)].enable_cron


def handler_allowed(handler: str, *, role: str | None = None) -> bool:
    """Return whether this worker role may execute ``handler``.

    - ``all``: any handler
    - ``scheduler``: no ``run_task`` payloads (function set excludes run_task)
    - ``agent``: general jobs; refuses handlers owned by specialized pools
    - specialized pools: only matching prefixes (fail closed for mismatches)
    """
    r = resolve_role(role)
    h = (handler or "").strip()
    if r == ROLE_ALL:
        return True
    if r == ROLE_SCHEDULER:
        return False
    if r == ROLE_AGENT:
        # Keep general/echo/chat on agent; route exclusive workloads to their pools.
        if h in {"github_issue_draft_pr"} or h.startswith(("coding.", "sandbox.")):
            return False
        if h.startswith(("artifact.", "render.", "qa.")):
            return False
        if h.startswith(("integration.", "webhook.", "sync.")):
            return False
        return True
    prefixes = ROLE_HANDLER_PREFIXES.get(r)
    if not prefixes:
        return True
    if r == ROLE_CODING:
        return any(h.startswith(p) for p in prefixes) or h == "github_issue_draft_pr"
    if not h:
        return False
    return any(h.startswith(p) for p in prefixes)
