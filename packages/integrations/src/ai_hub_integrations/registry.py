"""Connector registry — code-first catalog (admin UI can wrap later)."""

from __future__ import annotations

from typing import Any

from ai_hub_integrations.connectors.github import GitHubConnector
from ai_hub_integrations.connectors.google_calendar import GoogleCalendarConnector
from ai_hub_integrations.connectors.linear import LinearConnector
from ai_hub_integrations.connectors.meeting import MeetingConnector
from ai_hub_integrations.connectors.telegram_notify import TelegramNotifyConnector

CONNECTOR_REGISTRY: dict[str, Any] = {
    "github": GitHubConnector,
    "linear": LinearConnector,
    "google_calendar": GoogleCalendarConnector,
    "meeting": MeetingConnector,
    "telegram_notify": TelegramNotifyConnector,
}

# Explicitly not shipped — keep listed for honesty in docs/UI, not in registry
NOT_SHIPPED: tuple[dict[str, str], ...] = (
    {"provider_id": "gitlab", "category": "repository", "reason": "not_started"},
    {"provider_id": "jira", "category": "tracker", "reason": "linear_chosen_first"},
    {"provider_id": "microsoft_graph", "category": "calendar", "reason": "google_chosen_first"},
    {"provider_id": "zoom", "category": "meeting", "reason": "generic_meeting_ingest_only"},
    {"provider_id": "slack", "category": "notify", "reason": "not_started"},
    {"provider_id": "email", "category": "notify", "reason": "not_started"},
)


def get_connector(provider_id: str, *, mock: bool | None = None) -> Any:
    cls = CONNECTOR_REGISTRY.get(provider_id)
    if not cls:
        raise KeyError(f"unknown_connector:{provider_id}")
    return cls(mock=mock)


def list_connectors(*, mock: bool | None = None) -> list[dict[str, Any]]:
    out = []
    for pid, cls in CONNECTOR_REGISTRY.items():
        m = cls(mock=mock).manifest()
        out.append(
            {
                "provider_id": m.provider_id,
                "version": m.version,
                "display_name": m.display_name,
                "auth_type": m.auth_type,
                "required_scopes": list(m.required_scopes),
                "operations": [o.value for o in m.operations],
                "write_ops_require_approval": [o.value for o in m.write_ops_require_approval],
                "capabilities": [c.value for c in m.capabilities],
                "notes": m.notes,
                "retention_days_default": m.retention_days_default,
                "readiness": m.readiness.value,
                "category": m.category,
                "live_e2e": m.live_e2e,
                "mock_e2e": m.mock_e2e,
            }
        )
    return out


def catalog_with_gaps(*, mock: bool | None = None) -> dict[str, Any]:
    return {
        "connectors": list_connectors(mock=mock),
        "not_shipped": list(NOT_SHIPPED),
        "policy": {
            "category_ready_requires": "real_or_documented_mock_e2e_per_category",
            "tokens_never_in_llm_or_logs": True,
            "connected_requires_health": True,
        },
    }
