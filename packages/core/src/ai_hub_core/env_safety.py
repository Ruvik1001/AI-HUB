"""Production safety gates for dangerous env toggles."""

from __future__ import annotations

import os


def is_production() -> bool:
    env = (os.getenv("AIHUB_ENV") or os.getenv("ENVIRONMENT") or "").strip().lower()
    return env in {"prod", "production"}


def assert_ssh_production_safe() -> list[str]:
    """Return list of violations; empty if OK."""
    violations: list[str] = []
    if not is_production():
        return violations
    strict = os.getenv("SSH_STRICT_HOST_KEY", "1").strip().lower()
    if strict in {"0", "false", "no"}:
        violations.append("SSH_STRICT_HOST_KEY disabled in production")
    # Free-form shell is the dangerous escape hatch — require explicit unsafe flag.
    # SSH_ALLOW_ROOT alone is intentional for key-based structured ops on allowlisted hosts.
    if os.getenv("AIHUB_SSH_FREEFORM", "").strip().lower() in {"1", "true", "yes"}:
        if os.getenv("AIHUB_UNSAFE_OPERATOR", "").strip().lower() not in {"1", "true", "yes"}:
            violations.append("AIHUB_SSH_FREEFORM requires AIHUB_UNSAFE_OPERATOR in production")
    return violations
