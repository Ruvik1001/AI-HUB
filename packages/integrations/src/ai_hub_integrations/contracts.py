"""Connector contract — provider-neutral, orchestration-agnostic."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol


class ConnectorCapability(str, Enum):
    LIST = "list"
    READ = "read"
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    WEBHOOKS = "webhooks"
    SYNC = "sync"
    SEARCH = "search"


class ConnectorOp(str, Enum):
    """Normalized operations — connectors map provider APIs onto these."""

    LIST_REPOS = "list_repos"
    LIST_ISSUES = "list_issues"
    READ_ISSUE = "read_issue"
    CREATE_ISSUE = "create_issue"
    LIST_PRS = "list_prs"
    READ_PR = "read_pr"
    CREATE_PR = "create_pr"
    LIST_CHECKS = "list_checks"
    LIST_ISSUES_TRACKER = "list_tracker_issues"
    CREATE_TRACKER_ISSUE = "create_tracker_issue"
    UPDATE_TRACKER_ISSUE = "update_tracker_issue"
    LIST_EVENTS = "list_calendar_events"
    CREATE_EVENT = "create_calendar_event"
    UPDATE_EVENT = "update_calendar_event"
    CANCEL_EVENT = "cancel_calendar_event"
    INGEST_TRANSCRIPT = "ingest_transcript"
    MEETING_PREP = "meeting_prep"
    HEALTH = "health"


class ConnectorReadiness(str, Enum):
    """Honest category readiness — do not claim ready without E2E evidence."""

    READY = "ready"  # real E2E path proven (may still be mock+fixture)
    BETA = "beta"  # vertical works under mock; live optional/partial
    EXPERIMENTAL = "experimental"  # mock-only or incomplete live
    NOT_SHIPPED = "not_shipped"


@dataclass(frozen=True)
class CapabilityManifest:
    provider_id: str
    version: str
    display_name: str
    auth_type: str  # oauth2 | pat | mock | channel
    oauth_authorize_url: str | None
    oauth_token_url: str | None
    oauth_revoke_url: str | None
    required_scopes: tuple[str, ...]
    optional_scopes: tuple[str, ...] = ()
    capabilities: tuple[ConnectorCapability, ...] = ()
    operations: tuple[ConnectorOp, ...] = ()
    write_ops_require_approval: tuple[ConnectorOp, ...] = ()
    webhook_events: tuple[str, ...] = ()
    retention_days_default: int = 90
    notes: str = ""
    readiness: ConnectorReadiness = ConnectorReadiness.BETA
    category: str = "other"  # repository | tracker | calendar | meeting | notify
    live_e2e: str = "not_run"  # pass | not_run | n_a
    mock_e2e: str = "pass"  # pass | partial | fail | n_a


@dataclass
class ConnectorContext:
    hub_id: str
    user_id: str
    connection_id: str
    project_id: str | None = None
    access_token: str = ""  # in-memory only — never persist/log/prompt
    scopes: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    mock: bool = False


@dataclass
class OpResult:
    ok: bool
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    idempotency_key: str | None = None
    requires_approval: bool = False
    rate_limited: bool = False
    retry_after_sec: float | None = None
    reauth_required: bool = False


@dataclass
class NormalizedExternalItem:
    """Hub-facing shape after intake (before Task create)."""

    provider: str
    external_id: str
    kind: str  # issue | pr | event | meeting | notification
    title: str
    body: str = ""
    url: str | None = None
    status: str | None = None
    owner: str | None = None
    project_hint: str | None = None
    risk: str = "read"
    acceptance: list[str] = field(default_factory=list)
    raw_refs: dict[str, Any] = field(default_factory=dict)


class Connector(Protocol):
    def manifest(self) -> CapabilityManifest: ...

    async def authorize_url(
        self,
        *,
        state: str,
        redirect_uri: str,
        scopes: list[str],
        code_challenge: str | None = None,
    ) -> str: ...

    async def exchange_code(
        self, *, code: str, redirect_uri: str, code_verifier: str | None = None
    ) -> dict[str, Any]:
        """Return token payload: access_token, refresh_token?, expires_in?, scope?, account_id?."""
        ...

    async def refresh(self, *, refresh_token: str) -> dict[str, Any]: ...

    async def revoke(self, *, token: str) -> bool: ...

    async def execute(self, ctx: ConnectorContext, op: ConnectorOp, args: dict[str, Any]) -> OpResult: ...

    def verify_webhook(
        self, *, headers: dict[str, str], body: bytes, secret: str
    ) -> tuple[bool, str | None]:
        """Return (ok, delivery_id)."""
        ...

    def normalize_webhook(self, *, event_type: str, payload: dict[str, Any]) -> NormalizedExternalItem | None: ...
