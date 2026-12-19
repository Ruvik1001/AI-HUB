"""Fail-closed package requirements per worker role.

A role that claims integration/coding handlers must be able to import the owning
packages at process start. Soft-fail imports are not allowed for those roles.
"""

from __future__ import annotations

import importlib
from typing import Iterable

from ai_hub_worker.roles import (
    ROLE_ALL,
    ROLE_ARTIFACT,
    ROLE_CODING,
    ROLE_INTEGRATIONS,
    ROLE_SCHEDULER,
    ROLE_TOOLS,
    resolve_role,
)

# Importable module names required for the role to honor its claimed handlers.
ROLE_REQUIRED_MODULES: dict[str, tuple[str, ...]] = {
    ROLE_ALL: ("ai_hub_integrations",),
    ROLE_INTEGRATIONS: ("ai_hub_integrations",),
    ROLE_CODING: ("ai_hub_integrations",),
    ROLE_ARTIFACT: (),
    ROLE_TOOLS: (),
    ROLE_SCHEDULER: (),
}


def required_modules_for_role(role: str | None = None) -> tuple[str, ...]:
    return ROLE_REQUIRED_MODULES.get(resolve_role(role), ())


def missing_modules(modules: Iterable[str]) -> list[str]:
    missing: list[str] = []
    for name in modules:
        try:
            importlib.import_module(name)
        except Exception:  # noqa: BLE001 — any import failure is a missing capability
            missing.append(name)
    return missing


def assert_role_packages(*, role: str | None = None) -> None:
    """Raise RuntimeError if packages required by the worker role cannot be imported."""
    r = resolve_role(role)
    required = required_modules_for_role(r)
    missing = missing_modules(required)
    if missing:
        raise RuntimeError(
            f"Worker role {r!r} requires packages {list(required)} but failed to import "
            f"{missing}. Install them in the worker image or change AIHUB_WORKER_ROLE."
        )


def register_role_handlers(*, role: str | None = None) -> dict[str, bool]:
    """Register cross-package handlers when the role needs them. Fail closed on error."""
    r = resolve_role(role)
    assert_role_packages(role=r)
    registered = False
    if r in {ROLE_ALL, ROLE_INTEGRATIONS, ROLE_CODING}:
        from ai_hub_integrations.task_handlers import ensure_handlers_registered

        ensure_handlers_registered()
        registered = True
    return {"integrations_handlers": registered, "role": r}
