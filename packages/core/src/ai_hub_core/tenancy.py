"""Installation / hub / tenant scope model + deployment topology gates.

Server-derived authorization: hub identity always comes from process settings /
verified JWT match — never from request body fields alone.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum

from ai_hub_core.config import HubMode, Settings


class ScopeKind(str, Enum):
    """Logical scopes (not all are DB tables)."""

    INSTALLATION = "installation"  # one deploy / one Postgres DB recommended
    HUB = "hub"  # = tenant boundary (hub_id column + app.hub_id GUC)
    TENANT = "tenant"  # synonym of hub in AI-HUB
    ORGANIZATION = "organization"  # reserved; not a separate DB tenancy key yet
    PROJECT = "project"  # sub-hub resource; grants must not escalate to hub-wide
    USER = "user"  # subject within a hub


SCOPE_GLOSSARY: dict[str, str] = {
    ScopeKind.INSTALLATION.value: (
        "One running AI-HUB deploy (compose/k8s). Recommended: one dedicated Postgres "
        "database per installation. Schema/migrations are installation-scoped."
    ),
    ScopeKind.HUB.value: (
        "Primary tenancy key stored as hub_id on tenant-owned rows. Enforced by Postgres "
        "RLS via GUC app.hub_id (transaction-local)."
    ),
    ScopeKind.TENANT.value: "Synonym of hub in product language; same hub_id.",
    ScopeKind.ORGANIZATION.value: (
        "Future billing/org grouping. Not an independent RLS key in this release — "
        "do not accept org_id from clients as a tenancy boundary."
    ),
    ScopeKind.PROJECT.value: (
        "Hub-scoped workspace. MCP/project grants require exact project_id match; "
        "missing project context must deny project-scoped grants (no hub-wide escalate)."
    ),
    ScopeKind.USER.value: "Authenticated subject inside a hub (JWT sub + users row).",
}


@dataclass(frozen=True)
class ServerAuthzContext:
    """Immutable authz snapshot derived on the server."""

    hub_id: str
    user_id: str
    role: str
    project_id: str | None = None
    hub_mode: str = HubMode.DEDICATED.value


def resolve_hub_id_for_request(*, settings: Settings, token_hub_id: str | None) -> str:
    """Return the hub_id that must be used for RLS and queries.

    Dedicated (supported): settings.hub_id is authoritative; JWT must match.
    Shared: rejected unless AIHUB_ALLOW_SHARED_MULTI_TENANT is explicitly set
    (still unsupported for production — adversarial gates not closed).
    """
    expected = (settings.hub_id or "").strip()
    if not expected:
        raise ValueError("settings.hub_id required")
    token_hub = (token_hub_id or "").strip()
    if not token_hub:
        raise ValueError("token hub_id missing")
    if token_hub != expected:
        raise PermissionError("token_hub_mismatch")
    if settings.hub_mode == HubMode.SHARED:
        assert_shared_topology_allowed(settings)
        # Even when explicitly allowed for lab gates, still pin to settings.hub_id
        # for this process — multi-hub-per-process routing is NOT supported.
    return expected


def assert_shared_topology_allowed(settings: Settings) -> None:
    """Shared multi-tenant DB remains disabled/unsupported by default."""
    if settings.hub_mode != HubMode.SHARED:
        return
    allow = (os.getenv("AIHUB_ALLOW_SHARED_MULTI_TENANT") or "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    if not allow:
        raise RuntimeError(
            "HUB_MODE=shared is unsupported for commercial deploy. "
            "Use HUB_MODE=dedicated with one database per hub. "
            "Lab-only override: AIHUB_ALLOW_SHARED_MULTI_TENANT=1 "
            "(does not imply multi-tenant production readiness)."
        )


def production_profile() -> bool:
    return (os.getenv("AIHUB_EXECUTION_PROFILE") or "production").strip().lower() in {
        "production",
        "prod",
    }


def reject_client_tenancy_fields(payload: dict | None) -> None:
    """Hard reject body fields that must never redefine tenancy."""
    if not payload:
        return
    banned = {"hub_id", "tenant_id", "organization_id", "org_id"}
    hit = banned.intersection({str(k).lower() for k in payload})
    # Allow nested meta copies only if we strip — for top-level API bodies reject.
    if hit:
        raise PermissionError(f"client_tenancy_fields_forbidden:{sorted(hit)}")


def can_enable_operator_mode(
    *,
    role: str,
    hub_mode: HubMode | str,
    allowed_roles: list[str] | None = None,
) -> bool:
    """Whether Operator Mode may be enabled for this role.

    Default: owner only. Hub config may widen ``allowed_roles``; never implied by
    client-supplied fields. Topology (shared vs dedicated) does not relax the
    role gate — shared remains unsupported for multi-tenant production.
    """
    _ = hub_mode  # topology documented; role gate is independent
    role_key = (role or "").strip().lower()
    if allowed_roles:
        allow = {str(r).strip().lower() for r in allowed_roles if str(r).strip()}
        return role_key in allow
    return role_key == "owner"
