"""Google Calendar connector (vertical #3).

Calendar access ≠ meeting recording consent. Transcript ops live in meeting connector.
"""

from __future__ import annotations

import os
from typing import Any

from ai_hub_integrations.contracts import (
    CapabilityManifest,
    ConnectorCapability,
    ConnectorContext,
    ConnectorOp,
    ConnectorReadiness,
    NormalizedExternalItem,
    OpResult,
)
from ai_hub_integrations.oauth_flow import build_authorize_url

PROVIDER = "google_calendar"
AUTHZ = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
REVOKE = "https://oauth2.googleapis.com/revoke"


class GoogleCalendarConnector:
    def __init__(self, *, mock: bool | None = None) -> None:
        env_mock = os.getenv("AIHUB_INTEGRATIONS_MOCK", "").lower() in {"1", "true", "yes"}
        self.mock = env_mock if mock is None else mock
        self.client_id = os.getenv("GOOGLE_OAUTH_CLIENT_ID", "mock-google-client")
        self.client_secret = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", "mock-google-secret")

    def manifest(self) -> CapabilityManifest:
        return CapabilityManifest(
            provider_id=PROVIDER,
            version="0.1.0",
            display_name="Google Calendar",
            auth_type="mock" if self.mock else "oauth2",
            oauth_authorize_url=AUTHZ,
            oauth_token_url=TOKEN,
            oauth_revoke_url=REVOKE,
            required_scopes=("https://www.googleapis.com/auth/calendar.events",),
            capabilities=(
                ConnectorCapability.LIST,
                ConnectorCapability.READ,
                ConnectorCapability.CREATE,
                ConnectorCapability.UPDATE,
                ConnectorCapability.DELETE,
            ),
            operations=(
                ConnectorOp.LIST_EVENTS,
                ConnectorOp.CREATE_EVENT,
                ConnectorOp.UPDATE_EVENT,
                ConnectorOp.CANCEL_EVENT,
                ConnectorOp.MEETING_PREP,
                ConnectorOp.HEALTH,
            ),
            write_ops_require_approval=(
                ConnectorOp.CREATE_EVENT,
                ConnectorOp.UPDATE_EVENT,
                ConnectorOp.CANCEL_EVENT,
            ),
            notes=(
                "External invite send requires confirmation. "
                "Calendar scope does NOT grant transcript/recording consent. "
                "MS Graph not shipped. Live OAuth NOT RUN."
            ),
            readiness=ConnectorReadiness.EXPERIMENTAL,
            category="calendar",
            live_e2e="not_run",
            mock_e2e="pass",
        )

    async def authorize_url(
        self,
        *,
        state: str,
        redirect_uri: str,
        scopes: list[str],
        code_challenge: str | None = None,
    ) -> str:
        return build_authorize_url(
            AUTHZ,
            client_id=self.client_id,
            redirect_uri=redirect_uri,
            state=state,
            scopes=scopes or list(self.manifest().required_scopes),
            code_challenge=code_challenge,
            extra={"access_type": "offline", "prompt": "consent"},
        )

    async def exchange_code(
        self, *, code: str, redirect_uri: str, code_verifier: str | None = None
    ) -> dict[str, Any]:
        _ = redirect_uri, code_verifier
        if self.mock or code.startswith("mock_"):
            return {
                "access_token": f"ya29_mock_{code}",
                "refresh_token": f"1//mock_refresh_{code}",
                "token_type": "bearer",
                "scope": " ".join(self.manifest().required_scopes),
                "account_id": "user@example.com",
                "expires_at": None,
            }
        raise NotImplementedError("Set AIHUB_INTEGRATIONS_MOCK=1 or implement live Google token exchange")

    async def refresh(self, *, refresh_token: str) -> dict[str, Any]:
        if self.mock or refresh_token.startswith("1//mock"):
            return {
                "access_token": "ya29_mock_refreshed",
                "refresh_token": refresh_token,
                "scope": " ".join(self.manifest().required_scopes),
                "account_id": "user@example.com",
            }
        raise NotImplementedError("live Google refresh not configured")

    async def revoke(self, *, token: str) -> bool:
        _ = token
        return True

    async def execute(self, ctx: ConnectorContext, op: ConnectorOp, args: dict[str, Any]) -> OpResult:
        m = self.manifest()
        # External attendee invites need confirmation even after Hub approval
        if op == ConnectorOp.CREATE_EVENT and args.get("send_updates") in {"all", "externalOnly"}:
            if not args.get("_invite_confirmed"):
                return OpResult(
                    ok=False,
                    requires_approval=True,
                    error="invite_confirmation_required",
                    data={"op": op.value, "hint": "Confirm external invitation send"},
                )
        if op in m.write_ops_require_approval and not args.get("_approved"):
            return OpResult(ok=False, requires_approval=True, error="approval_required", data={"op": op.value})
        if op == ConnectorOp.HEALTH:
            return OpResult(ok=True, data={"provider": PROVIDER, "mock": self.mock or ctx.mock})
        if op == ConnectorOp.LIST_EVENTS:
            return OpResult(
                ok=True,
                data={
                    "events": [
                        {
                            "id": "evt_1",
                            "summary": "Mock standup",
                            "start": {"dateTime": "2026-03-18T10:00:00+03:00", "timeZone": "Europe/Moscow"},
                            "end": {"dateTime": "2026-03-18T10:30:00+03:00", "timeZone": "Europe/Moscow"},
                            "attendees": [{"email": "a@example.com"}],
                        }
                    ]
                },
            )
        if op == ConnectorOp.MEETING_PREP:
            return OpResult(
                ok=True,
                data={
                    "prep": {
                        "event_id": args.get("event_id"),
                        "agenda_hints": ["Review open PRs", "Risks"],
                        "project_context_used": bool(args.get("project_id")),
                        "transcript_access": False,
                        "note": "Calendar access does not include recording/transcript consent",
                    }
                },
            )
        if op == ConnectorOp.CREATE_EVENT:
            # Idempotent create: same client key → same event id (mock + live intent)
            ikey = str(args.get("idempotency_key") or args.get("client_request_id") or "").strip()
            eid = f"evt_{ikey[:24]}" if ikey else "evt_new"
            tz = str(args.get("timeZone") or args.get("timezone") or "UTC")
            return OpResult(
                ok=True,
                data={
                    "id": eid,
                    "htmlLink": f"https://calendar.google.com/event?eid={eid}",
                    "timeZone": tz,
                    "recurrence": args.get("recurrence"),
                },
                idempotency_key=ikey or None,
            )
        if op == ConnectorOp.UPDATE_EVENT:
            return OpResult(ok=True, data={"id": args.get("event_id"), "updated": True})
        if op == ConnectorOp.CANCEL_EVENT:
            return OpResult(ok=True, data={"id": args.get("event_id"), "cancelled": True})
        return OpResult(ok=False, error=f"unsupported_op:{op.value}")

    def verify_webhook(self, *, headers: dict[str, str], body: bytes, secret: str) -> tuple[bool, str | None]:
        _ = headers, body, secret
        # Google push notifications use channel tokens — validate channel id in production
        return self.mock, headers.get("X-Goog-Channel-Id") or "gcal-channel"

    def normalize_webhook(self, *, event_type: str, payload: dict[str, Any]) -> NormalizedExternalItem | None:
        _ = event_type
        eid = str(payload.get("id") or "")
        if not eid:
            return None
        return NormalizedExternalItem(
            provider=PROVIDER,
            external_id=f"gcal:{eid}",
            kind="event",
            title=str(payload.get("summary") or "Calendar event"),
            risk="read",
            raw_refs={"id": eid},
        )
