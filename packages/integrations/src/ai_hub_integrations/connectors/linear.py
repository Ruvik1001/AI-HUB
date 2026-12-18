"""Linear task-tracker connector (vertical #2) — mock-first, OAuth-ready."""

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
from ai_hub_integrations.webhook_security import linear_signature_ok

PROVIDER = "linear"
AUTHZ = "https://linear.app/oauth/authorize"
TOKEN = "https://api.linear.app/oauth/token"


class LinearConnector:
    def __init__(self, *, mock: bool | None = None) -> None:
        env_mock = os.getenv("AIHUB_INTEGRATIONS_MOCK", "").lower() in {"1", "true", "yes"}
        self.mock = env_mock if mock is None else mock
        self.client_id = os.getenv("LINEAR_OAUTH_CLIENT_ID", "mock-linear-client")
        self.client_secret = os.getenv("LINEAR_OAUTH_CLIENT_SECRET", "mock-linear-secret")

    def manifest(self) -> CapabilityManifest:
        return CapabilityManifest(
            provider_id=PROVIDER,
            version="0.1.0",
            display_name="Linear",
            auth_type="mock" if self.mock else "oauth2",
            oauth_authorize_url=AUTHZ,
            oauth_token_url=TOKEN,
            oauth_revoke_url=None,
            required_scopes=("read", "write", "issues:create"),
            capabilities=(
                ConnectorCapability.LIST,
                ConnectorCapability.READ,
                ConnectorCapability.CREATE,
                ConnectorCapability.UPDATE,
                ConnectorCapability.WEBHOOKS,
            ),
            operations=(
                ConnectorOp.LIST_ISSUES_TRACKER,
                ConnectorOp.CREATE_TRACKER_ISSUE,
                ConnectorOp.UPDATE_TRACKER_ISSUE,
                ConnectorOp.HEALTH,
            ),
            write_ops_require_approval=(
                ConnectorOp.CREATE_TRACKER_ISSUE,
                ConnectorOp.UPDATE_TRACKER_ISSUE,
            ),
            webhook_events=("Issue", "Comment"),
            notes="First full task-tracker connector (mock E2E). Live OAuth NOT RUN. Jira not shipped.",
            readiness=ConnectorReadiness.EXPERIMENTAL,
            category="tracker",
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
            extra={"actor": "user"},
        )

    async def exchange_code(
        self, *, code: str, redirect_uri: str, code_verifier: str | None = None
    ) -> dict[str, Any]:
        _ = redirect_uri, code_verifier
        if self.mock or code.startswith("mock_"):
            return {
                "access_token": f"lin_mock_{code}",
                "refresh_token": f"lin_refresh_{code}",
                "token_type": "bearer",
                "scope": " ".join(self.manifest().required_scopes),
                "account_id": "mock-linear-user",
            }
        raise NotImplementedError("Set AIHUB_INTEGRATIONS_MOCK=1 or implement live Linear token exchange")

    async def refresh(self, *, refresh_token: str) -> dict[str, Any]:
        if self.mock or refresh_token.startswith("lin_"):
            return {
                "access_token": f"{refresh_token}_access",
                "refresh_token": refresh_token,
                "scope": " ".join(self.manifest().required_scopes),
                "account_id": "mock-linear-user",
            }
        raise NotImplementedError("live Linear refresh not configured")

    async def revoke(self, *, token: str) -> bool:
        _ = token
        return True

    async def execute(self, ctx: ConnectorContext, op: ConnectorOp, args: dict[str, Any]) -> OpResult:
        m = self.manifest()
        if op in m.write_ops_require_approval and not args.get("_approved"):
            return OpResult(ok=False, requires_approval=True, error="approval_required", data={"op": op.value})
        if op == ConnectorOp.HEALTH:
            return OpResult(ok=True, data={"provider": PROVIDER, "mock": self.mock or ctx.mock})
        if op == ConnectorOp.LIST_ISSUES_TRACKER:
            return OpResult(
                ok=True,
                data={"issues": [{"id": "LIN-1", "title": "Mock Linear issue", "state": "Todo"}]},
            )
        if op == ConnectorOp.CREATE_TRACKER_ISSUE:
            return OpResult(ok=True, data={"id": "LIN-42", "url": "https://linear.app/issue/LIN-42"})
        if op == ConnectorOp.UPDATE_TRACKER_ISSUE:
            return OpResult(ok=True, data={"id": args.get("id"), "updated": True})
        return OpResult(ok=False, error=f"unsupported_op:{op.value}")

    def verify_webhook(self, *, headers: dict[str, str], body: bytes, secret: str) -> tuple[bool, str | None]:
        sig = headers.get("Linear-Signature") or headers.get("linear-signature") or ""
        delivery = headers.get("Linear-Delivery") or headers.get("linear-delivery") or "linear-delivery"
        if self.mock and (secret == "mock" or not secret):
            return True, delivery
        return linear_signature_ok(body=body, signature_header=sig, secret=secret), delivery

    def normalize_webhook(self, *, event_type: str, payload: dict[str, Any]) -> NormalizedExternalItem | None:
        data = payload.get("data") or payload
        issue_id = str(data.get("id") or data.get("issueId") or "")
        if not issue_id:
            return None
        return NormalizedExternalItem(
            provider=PROVIDER,
            external_id=f"linear:{issue_id}",
            kind="issue",
            title=str(data.get("title") or f"Linear {issue_id}"),
            body=str(data.get("description") or "")[:4000],
            url=data.get("url"),
            status=str((data.get("state") or {}).get("name") if isinstance(data.get("state"), dict) else data.get("state") or ""),
            risk="read",
            acceptance=[f"Triage Linear {issue_id}"],
            raw_refs={"event": event_type, "id": issue_id},
        )
