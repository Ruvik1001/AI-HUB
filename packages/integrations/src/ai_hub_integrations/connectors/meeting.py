"""Meeting ingestion connector — explicit consent required for transcripts.

Independent from calendar OAuth. User must grant meeting_record scope + Hub consent flag.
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

PROVIDER = "meeting"


class MeetingConnector:
    def __init__(self, *, mock: bool | None = None) -> None:
        env_mock = os.getenv("AIHUB_INTEGRATIONS_MOCK", "").lower() in {"1", "true", "yes"}
        self.mock = env_mock if mock is None else mock

    def manifest(self) -> CapabilityManifest:
        return CapabilityManifest(
            provider_id=PROVIDER,
            version="0.1.0",
            display_name="Meeting ingestion",
            auth_type="mock",
            oauth_authorize_url=None,
            oauth_token_url=None,
            oauth_revoke_url=None,
            required_scopes=("meeting_transcript:read",),
            capabilities=(ConnectorCapability.READ, ConnectorCapability.CREATE),
            operations=(ConnectorOp.INGEST_TRANSCRIPT, ConnectorOp.MEETING_PREP, ConnectorOp.HEALTH),
            write_ops_require_approval=(ConnectorOp.INGEST_TRANSCRIPT,),
            retention_days_default=30,
            notes=(
                "Transcript ingestion requires: (1) provider permission, "
                "(2) explicit Hub consent flag transcript_consent=true on connection meta. "
                "Calendar OAuth alone is NOT consent. Zoom/Meet/Teams live APIs NOT RUN."
            ),
            readiness=ConnectorReadiness.EXPERIMENTAL,
            category="meeting",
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
        _ = state, redirect_uri, scopes, code_challenge
        raise ValueError("meeting_connector_uses_explicit_consent_not_browser_oauth")

    async def exchange_code(
        self, *, code: str, redirect_uri: str, code_verifier: str | None = None
    ) -> dict[str, Any]:
        _ = code, redirect_uri, code_verifier
        raise ValueError("meeting_connector_no_oauth_code_exchange")

    async def refresh(self, *, refresh_token: str) -> dict[str, Any]:
        _ = refresh_token
        raise ValueError("meeting_connector_no_refresh")

    async def revoke(self, *, token: str) -> bool:
        _ = token
        return True

    async def execute(self, ctx: ConnectorContext, op: ConnectorOp, args: dict[str, Any]) -> OpResult:
        if op == ConnectorOp.HEALTH:
            return OpResult(
                ok=True,
                data={
                    "provider": PROVIDER,
                    "transcript_consent": bool((ctx.meta or {}).get("transcript_consent")),
                },
            )
        if op == ConnectorOp.INGEST_TRANSCRIPT:
            if not (ctx.meta or {}).get("transcript_consent"):
                return OpResult(
                    ok=False,
                    error="transcript_consent_required",
                    data={"hint": "Set connection.meta.transcript_consent=true after explicit user consent"},
                )
            if "meeting_transcript:read" not in (ctx.scopes or []) and not (self.mock or ctx.mock):
                return OpResult(ok=False, error="missing_scope:meeting_transcript:read", reauth_required=True)
            if not args.get("_approved"):
                return OpResult(ok=False, requires_approval=True, error="approval_required")
            # Action items stay draft until user confirms push to tracker
            return OpResult(
                ok=True,
                data={
                    "summary": args.get("summary") or "Mock meeting summary",
                    "decisions": args.get("decisions") or ["Ship connector framework"],
                    "action_items": args.get("action_items")
                    or [
                        {
                            "title": "Open GitHub issue for follow-up",
                            "owner": None,
                            "deadline": None,
                            "status": "draft_pending_user_edit",
                        }
                    ],
                    "pii_redacted": True,
                    "retention_days": self.manifest().retention_days_default,
                    "push_to_tracker": False,
                },
            )
        if op == ConnectorOp.MEETING_PREP:
            return OpResult(
                ok=True,
                data={"prep": {"from_calendar_only": True, "transcript_used": False}},
            )
        return OpResult(ok=False, error=f"unsupported_op:{op.value}")

    def verify_webhook(self, *, headers: dict[str, str], body: bytes, secret: str) -> tuple[bool, str | None]:
        _ = headers, body, secret
        return False, None

    def normalize_webhook(self, *, event_type: str, payload: dict[str, Any]) -> NormalizedExternalItem | None:
        _ = event_type, payload
        return None
