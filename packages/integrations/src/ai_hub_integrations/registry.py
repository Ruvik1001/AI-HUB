"""Connector registry — code-first catalog (admin UI can wrap later)."""

from __future__ import annotations

from typing import Any

from ai_hub_integrations.connectors.github import GitHubConnector
from ai_hub_integrations.connectors.google_calendar import GoogleCalendarConnector
from ai_hub_integrations.connectors.linear import LinearConnector
from ai_hub_integrations.connectors.meeting import MeetingConnector

CONNECTOR_REGISTRY: dict[str, Any] = {
    "github": GitHubConnector,
    "linear": LinearConnector,
    "google_calendar": GoogleCalendarConnector,
    "meeting": MeetingConnector,
}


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
            }
        )
    return out
