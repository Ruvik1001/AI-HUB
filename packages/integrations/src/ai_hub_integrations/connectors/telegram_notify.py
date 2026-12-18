"""Telegram notification bridge — channel notify, not a SaaS OAuth connector.

Uses Hub bot token from env; delivery status is best-effort. Slack/email not shipped.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from ai_hub_integrations.contracts import (
    CapabilityManifest,
    ConnectorCapability,
    ConnectorContext,
    ConnectorOp,
    ConnectorReadiness,
    NormalizedExternalItem,
    OpResult,
)
from ai_hub_integrations.rate_limit import with_backoff

PROVIDER = "telegram_notify"


class TelegramNotifyConnector:
    def __init__(self, *, mock: bool | None = None) -> None:
        env_mock = os.getenv("AIHUB_INTEGRATIONS_MOCK", "").lower() in {"1", "true", "yes"}
        self.mock = env_mock if mock is None else mock
        self.bot_token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()

    def manifest(self) -> CapabilityManifest:
        return CapabilityManifest(
            provider_id=PROVIDER,
            version="0.1.0",
            display_name="Telegram notifications",
            auth_type="channel",
            oauth_authorize_url=None,
            oauth_token_url=None,
            oauth_revoke_url=None,
            required_scopes=("notify:send",),
            capabilities=(ConnectorCapability.CREATE,),
            operations=(ConnectorOp.HEALTH,),
            write_ops_require_approval=(),
            notes=(
                "Channel bridge via TELEGRAM_BOT_TOKEN — not OAuth SaaS. "
                "Slack/email connectors NOT SHIPPED. Live send requires bot token."
            ),
            readiness=ConnectorReadiness.BETA if self.bot_token else ConnectorReadiness.EXPERIMENTAL,
            category="notify",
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
        raise ValueError("telegram_notify_uses_bot_token_env_not_oauth")

    async def exchange_code(
        self, *, code: str, redirect_uri: str, code_verifier: str | None = None
    ) -> dict[str, Any]:
        _ = code, redirect_uri, code_verifier
        if self.mock:
            return {
                "access_token": "tg_mock_bot",
                "account_id": "mock-bot",
                "scope": "notify:send",
            }
        if not self.bot_token:
            raise ValueError("TELEGRAM_BOT_TOKEN_required")
        # Validate token with getMe before claiming connected
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.get(f"https://api.telegram.org/bot{self.bot_token}/getMe")
            r.raise_for_status()
            data = r.json()
            if not data.get("ok"):
                raise ValueError("telegram_getMe_failed")
            username = (data.get("result") or {}).get("username") or "bot"
        return {
            "access_token": "tg_env_ref",  # never store raw bot token in connection blob when using env
            "account_id": username,
            "scope": "notify:send",
            "token_source": "env:TELEGRAM_BOT_TOKEN",
        }

    async def refresh(self, *, refresh_token: str) -> dict[str, Any]:
        _ = refresh_token
        return await self.exchange_code(code="refresh", redirect_uri="")

    async def revoke(self, *, token: str) -> bool:
        _ = token
        return True

    async def execute(self, ctx: ConnectorContext, op: ConnectorOp, args: dict[str, Any]) -> OpResult:
        if op == ConnectorOp.HEALTH:
            if self.mock or ctx.mock:
                return OpResult(ok=True, data={"status": "ok", "mock": True, "provider": PROVIDER})
            if not self.bot_token:
                return OpResult(ok=False, error="TELEGRAM_BOT_TOKEN_missing")
            try:

                async def _probe():
                    async with httpx.AsyncClient(timeout=15.0) as client:
                        r = await client.get(f"https://api.telegram.org/bot{self.bot_token}/getMe")
                        r.raise_for_status()
                        return r.json()

                data = await with_backoff(_probe, retries=2)
                return OpResult(
                    ok=bool(data.get("ok")),
                    data={"status": "ok", "bot": (data.get("result") or {}).get("username")},
                )
            except Exception as exc:  # noqa: BLE001
                return OpResult(ok=False, error=str(exc)[:200])
        if op.value == "send_notification" or args.get("action") == "send":
            # Keep notify as args-driven until ConnectorOp grows SEND_NOTIFY
            chat_id = str(args.get("chat_id") or "")
            text = str(args.get("text") or "")[:3500]
            if not chat_id or not text:
                return OpResult(ok=False, error="chat_id_and_text_required")
            if self.mock or ctx.mock:
                return OpResult(
                    ok=True,
                    data={"delivered": True, "mock": True, "chat_id": chat_id},
                    idempotency_key=str(args.get("idempotency_key") or f"tg:{chat_id}:{hash(text)}"),
                )
            if not self.bot_token:
                return OpResult(ok=False, error="TELEGRAM_BOT_TOKEN_missing")
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    r = await client.post(
                        f"https://api.telegram.org/bot{self.bot_token}/sendMessage",
                        json={"chat_id": chat_id, "text": text},
                    )
                    if r.status_code == 429:
                        return OpResult(ok=False, rate_limited=True, retry_after_sec=2.0, error="rate_limited")
                    r.raise_for_status()
                    body = r.json()
                return OpResult(
                    ok=bool(body.get("ok")),
                    data={"delivered": bool(body.get("ok")), "message_id": (body.get("result") or {}).get("message_id")},
                    idempotency_key=str(args.get("idempotency_key") or ""),
                )
            except Exception as exc:  # noqa: BLE001
                return OpResult(ok=False, error=str(exc)[:200])
        return OpResult(ok=False, error=f"unsupported_op:{op.value}")

    def verify_webhook(
        self, *, headers: dict[str, str], body: bytes, secret: str
    ) -> tuple[bool, str | None]:
        _ = headers, body, secret
        return False, None

    def normalize_webhook(
        self, *, event_type: str, payload: dict[str, Any]
    ) -> NormalizedExternalItem | None:
        _ = event_type, payload
        return None
