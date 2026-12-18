"""Connection CRUD + OAuth complete + execute with encrypted tokens."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from ai_hub_core.audit import write_audit
from ai_hub_core.models import IntegrationConnection, SyncCursor, WebhookEvent
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub_integrations.contracts import ConnectorContext, ConnectorOp, OpResult
from ai_hub_integrations.oauth_flow import begin_oauth, pkce_challenge, pop_oauth_state
from ai_hub_integrations.registry import get_connector
from ai_hub_integrations.secret_box import (
    decrypt_token_blob,
    encrypt_token_blob,
    public_token_meta,
    redact_dict,
)
from ai_hub_integrations.webhook_security import delivery_fingerprint, idempotency_key_for_item


class ConnectionService:
    def __init__(self, session: AsyncSession, hub_id: str, user_id: uuid.UUID):
        self.session = session
        self.hub_id = hub_id
        self.user_id = user_id

    def _public(self, row: IntegrationConnection) -> dict[str, Any]:
        meta = {}
        try:
            blob = decrypt_token_blob(row.secret_blob) if row.secret_blob else {}
            meta = public_token_meta(blob)
        except Exception:  # noqa: BLE001
            meta = {"has_access_token": bool(row.secret_blob), "error": "decrypt_failed"}
        row_meta = redact_dict(dict(row.meta or {}))
        return {
            "id": str(row.id),
            "provider": row.provider,
            "status": row.status,
            "scopes": list(row.scopes or []),
            "external_account_id": row.external_account_id,
            "project_id": str(row.project_id) if row.project_id else None,
            "owner_user_id": str(row.user_id),
            "meta": row_meta,
            "token": meta,
            "health": row_meta.get("last_health"),
            "last_sync_at": row_meta.get("last_sync_at"),
            "last_error": row_meta.get("last_error"),
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }

    async def list_connections(self) -> list[dict[str, Any]]:
        q = await self.session.execute(
            select(IntegrationConnection).where(
                IntegrationConnection.hub_id == self.hub_id,
                IntegrationConnection.user_id == self.user_id,
            )
        )
        return [self._public(r) for r in q.scalars().all()]

    async def get(self, connection_id: uuid.UUID) -> IntegrationConnection | None:
        q = await self.session.execute(
            select(IntegrationConnection).where(
                IntegrationConnection.id == connection_id,
                IntegrationConnection.hub_id == self.hub_id,
                IntegrationConnection.user_id == self.user_id,
            )
        )
        return q.scalar_one_or_none()

    async def start_oauth(
        self,
        *,
        provider: str,
        redirect_uri: str,
        scopes: list[str] | None = None,
        project_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        conn = get_connector(provider)
        m = conn.manifest()
        sc = list(scopes or m.required_scopes)
        state, verifier = begin_oauth(
            provider=provider,
            hub_id=self.hub_id,
            user_id=str(self.user_id),
            redirect_uri=redirect_uri,
            scopes=sc,
            project_id=str(project_id) if project_id else None,
            use_pkce=True,
        )
        challenge = pkce_challenge(verifier) if verifier else None
        url = await conn.authorize_url(
            state=state,
            redirect_uri=redirect_uri,
            scopes=sc,
            code_challenge=challenge,
        )
        await write_audit(
            self.session,
            hub_id=self.hub_id,
            user_id=self.user_id,
            action="integration.oauth.start",
            resource=provider,
            details={
                "scopes": sc,
                "project_id": str(project_id) if project_id else None,
                "pkce": bool(challenge),
            },
        )
        return {
            "authorize_url": url,
            "state": state,
            "code_challenge": challenge,
            "pkce": bool(challenge),
            "provider": provider,
        }

    async def complete_oauth(
        self,
        *,
        state: str,
        code: str,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        st = pop_oauth_state(state)
        if not st or st.hub_id != self.hub_id or st.user_id != str(self.user_id):
            raise ValueError("invalid_or_expired_oauth_state")
        conn = get_connector(st.provider)
        tokens = await conn.exchange_code(
            code=code, redirect_uri=st.redirect_uri, code_verifier=st.code_verifier
        )
        # Never leave raw secrets in audit/meta
        account = str(tokens.get("account_id") or tokens.get("login") or "unknown")
        q = await self.session.execute(
            select(IntegrationConnection).where(
                IntegrationConnection.hub_id == self.hub_id,
                IntegrationConnection.user_id == self.user_id,
                IntegrationConnection.provider == st.provider,
                IntegrationConnection.external_account_id == account,
            )
        )
        row = q.scalar_one_or_none()
        blob = encrypt_token_blob(tokens)
        scopes = st.scopes
        if isinstance(tokens.get("scope"), str) and tokens["scope"].strip():
            scopes = tokens["scope"].replace(",", " ").split()
        project_uuid = uuid.UUID(st.project_id) if st.project_id else None
        base_meta = {**(row.meta if row else {}), **(meta or {})}
        base_meta.pop("access_token", None)
        base_meta.pop("refresh_token", None)
        # Do not mark connected until HEALTH succeeds
        if row:
            row.secret_blob = blob
            row.scopes = scopes
            row.status = "connecting"
            row.meta = base_meta
            if project_uuid:
                row.project_id = project_uuid
            row.updated_at = datetime.now(UTC)
        else:
            row = IntegrationConnection(
                hub_id=self.hub_id,
                user_id=self.user_id,
                provider=st.provider,
                status="connecting",
                scopes=scopes,
                external_account_id=account,
                secret_blob=blob,
                project_id=project_uuid,
                meta=base_meta,
            )
            self.session.add(row)
        await self.session.flush()

        health = await self._probe_health(row, tokens)
        row.meta = {
            **(row.meta or {}),
            "last_health": health,
            "last_health_at": datetime.now(UTC).isoformat(),
        }
        if health.get("ok"):
            row.status = "connected"
            row.meta.pop("last_error", None)
        else:
            row.status = "error"
            row.meta["last_error"] = str(health.get("error") or "health_failed")[:300]
        row.updated_at = datetime.now(UTC)
        await self.session.flush()
        await write_audit(
            self.session,
            hub_id=self.hub_id,
            user_id=self.user_id,
            action="integration.oauth.complete",
            resource=str(row.id),
            details={
                "provider": st.provider,
                "account_id": account,
                "status": row.status,
                "health_ok": bool(health.get("ok")),
            },
        )
        return self._public(row)

    async def _probe_health(self, row: IntegrationConnection, tokens: dict[str, Any]) -> dict[str, Any]:
        try:
            conn = get_connector(row.provider)
            ctx = self._ctx(row, tokens)
            result = await conn.execute(ctx, ConnectorOp.HEALTH, {})
            return {
                "ok": bool(result.ok),
                "error": result.error,
                "data": redact_dict(dict(result.data or {})),
            }
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)[:200]}

    async def revoke(self, connection_id: uuid.UUID) -> dict[str, Any]:
        row = await self.get(connection_id)
        if not row:
            raise ValueError("connection_not_found")
        conn = get_connector(row.provider)
        try:
            tokens = decrypt_token_blob(row.secret_blob) if row.secret_blob else {}
            if tokens.get("access_token"):
                await conn.revoke(token=str(tokens["access_token"]))
        except Exception:  # noqa: BLE001
            pass
        row.status = "revoked"
        row.secret_blob = ""
        row.updated_at = datetime.now(UTC)
        await write_audit(
            self.session,
            hub_id=self.hub_id,
            user_id=self.user_id,
            action="integration.revoke",
            resource=str(row.id),
            details={"provider": row.provider},
        )
        await self.session.flush()
        return self._public(row)

    async def refresh_if_needed(self, row: IntegrationConnection) -> IntegrationConnection:
        if not row.secret_blob:
            row.status = "reauth_required"
            return row
        tokens = decrypt_token_blob(row.secret_blob)
        if not tokens.get("refresh_token"):
            return row
        # Expired scopes marker
        if row.status == "reauth_required":
            return row
        try:
            conn = get_connector(row.provider)
            new_tokens = await conn.refresh(refresh_token=str(tokens["refresh_token"]))
            merged = {**tokens, **new_tokens}
            row.secret_blob = encrypt_token_blob(merged)
            row.status = "connected"
            row.updated_at = datetime.now(UTC)
            await self.session.flush()
        except Exception:  # noqa: BLE001
            row.status = "reauth_required"
            await self.session.flush()
        return row

    def _ctx(self, row: IntegrationConnection, tokens: dict[str, Any]) -> ConnectorContext:
        return ConnectorContext(
            hub_id=self.hub_id,
            user_id=str(self.user_id),
            connection_id=str(row.id),
            project_id=str(row.project_id) if row.project_id else None,
            access_token=str(tokens.get("access_token") or ""),
            scopes=list(row.scopes or []),
            meta=dict(row.meta or {}),
            mock=str(tokens.get("access_token") or "").startswith(
                ("gho_mock", "lin_mock", "ya29_mock", "tg_mock")
            ),
        )

    async def diagnostics(self, connection_id: uuid.UUID) -> dict[str, Any]:
        """Permission test + health + cursor summary — never returns tokens."""
        row = await self.get(connection_id)
        if not row:
            raise ValueError("connection_not_found")
        tokens = decrypt_token_blob(row.secret_blob) if row.secret_blob else {}
        health = await self._probe_health(row, tokens)
        cursors: list[dict[str, Any]] = []
        q = await self.session.execute(
            select(SyncCursor).where(
                SyncCursor.hub_id == self.hub_id,
                SyncCursor.connection_id == row.id,
            )
        )
        for c in q.scalars().all():
            cursors.append(
                {
                    "resource": c.resource,
                    "cursor": c.cursor,
                    "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                }
            )
        row.meta = {
            **(row.meta or {}),
            "last_health": health,
            "last_health_at": datetime.now(UTC).isoformat(),
            "last_sync_at": cursors[0]["updated_at"] if cursors else (row.meta or {}).get("last_sync_at"),
        }
        if health.get("ok") and row.status in {"connecting", "error", "connected"}:
            row.status = "connected"
            row.meta.pop("last_error", None)
        elif not health.get("ok"):
            row.meta["last_error"] = str(health.get("error") or "health_failed")[:300]
        row.updated_at = datetime.now(UTC)
        await self.session.flush()
        pub = self._public(row)
        pub["cursors"] = cursors
        pub["permission_test"] = health
        return pub

    async def execute(
        self,
        connection_id: uuid.UUID,
        op: str,
        args: dict[str, Any] | None = None,
        *,
        approved: bool = False,
    ) -> OpResult:
        row = await self.get(connection_id)
        if not row:
            return OpResult(ok=False, error="connection_not_found")
        if row.status == "revoked":
            return OpResult(ok=False, error="connection_revoked", reauth_required=True)
        row = await self.refresh_if_needed(row)
        if row.status == "reauth_required":
            return OpResult(ok=False, error="reauth_required", reauth_required=True)
        tokens = decrypt_token_blob(row.secret_blob) if row.secret_blob else {}
        # Scope check for expired/missing scopes
        conn = get_connector(row.provider)
        m = conn.manifest()
        have = set(row.scopes or [])
        need = set(m.required_scopes)
        if need and not need.issubset(have) and not self._ctx(row, tokens).mock:
            return OpResult(ok=False, error="expired_or_missing_scopes", reauth_required=True, data={"need": sorted(need - have)})
        op_enum = ConnectorOp(op)
        call_args = dict(args or {})
        if approved:
            call_args["_approved"] = True
        result = await conn.execute(self._ctx(row, tokens), op_enum, call_args)
        await write_audit(
            self.session,
            hub_id=self.hub_id,
            user_id=self.user_id,
            action="integration.execute",
            resource=str(row.id),
            details={
                "provider": row.provider,
                "op": op,
                "ok": result.ok,
                "requires_approval": result.requires_approval,
                "error": result.error,
                # never log tokens
            },
        )
        return result

    async def ingest_webhook(
        self,
        *,
        provider: str,
        headers: dict[str, str],
        body: bytes,
        event_type: str,
        payload: dict[str, Any],
        webhook_secret: str,
        connection_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        conn = get_connector(provider)
        ok, delivery_id = conn.verify_webhook(headers=headers, body=body, secret=webhook_secret)
        if not ok:
            try:
                from ai_hub_core.observability.metrics import record_integration_sync

                record_integration_sync(outcome="fail", provider=provider)
            except Exception:  # noqa: BLE001
                pass
            return {"ok": False, "error": "invalid_signature"}
        delivery_id = delivery_id or delivery_fingerprint(provider, str(hash(body)))
        # Idempotent insert
        fp = delivery_fingerprint(provider, delivery_id)
        existing = await self.session.execute(
            select(WebhookEvent).where(
                WebhookEvent.hub_id == self.hub_id,
                WebhookEvent.delivery_fingerprint == fp,
            )
        )
        if existing.scalar_one_or_none():
            try:
                from ai_hub_core.observability.metrics import record_integration_sync

                record_integration_sync(outcome="deduped", provider=provider)
            except Exception:  # noqa: BLE001
                pass
            return {"ok": True, "deduped": True, "delivery_id": delivery_id}

        item = conn.normalize_webhook(event_type=event_type, payload=payload)
        ev = WebhookEvent(
            hub_id=self.hub_id,
            provider=provider,
            connection_id=connection_id,
            delivery_id=delivery_id,
            delivery_fingerprint=fp,
            event_type=event_type,
            status="received",
            payload_meta={
                "keys": sorted(payload.keys())[:40],
                "normalized": bool(item),
                "external_id": item.external_id if item else None,
            },
        )
        self.session.add(ev)
        await self.session.flush()

        task_info = None
        if item:
            from ai_hub_integrations.task_intake import intake_external_item

            task_info = await intake_external_item(
                self.session,
                hub_id=self.hub_id,
                user_id=self.user_id,
                item=item,
                connection_id=connection_id,
            )
            ev.status = "processed"
            ev.task_id = uuid.UUID(task_info["task_id"]) if task_info.get("task_id") else None
        else:
            ev.status = "ignored"
        await self.session.flush()
        await write_audit(
            self.session,
            hub_id=self.hub_id,
            user_id=self.user_id,
            action="integration.webhook",
            resource=provider,
            details={"delivery_id": delivery_id, "event_type": event_type, "status": ev.status},
        )
        try:
            from ai_hub_core.observability.metrics import record_integration_sync

            outcome = "success" if ev.status == "processed" else ("ignored" if ev.status == "ignored" else "success")
            record_integration_sync(outcome=outcome, provider=provider)
        except Exception:  # noqa: BLE001
            pass
        return {
            "ok": True,
            "deduped": False,
            "delivery_id": delivery_id,
            "status": ev.status,
            "task": task_info,
            "idempotency_key": idempotency_key_for_item(item.provider, item.external_id, item.kind)
            if item
            else None,
        }

    async def get_cursor(self, connection_id: uuid.UUID, resource: str) -> dict[str, Any] | None:
        q = await self.session.execute(
            select(SyncCursor).where(
                SyncCursor.hub_id == self.hub_id,
                SyncCursor.connection_id == connection_id,
                SyncCursor.resource == resource,
            )
        )
        row = q.scalar_one_or_none()
        if not row:
            return None
        return {"resource": row.resource, "cursor": row.cursor, "updated_at": row.updated_at.isoformat() if row.updated_at else None}

    async def set_cursor(self, connection_id: uuid.UUID, resource: str, cursor: dict[str, Any]) -> None:
        q = await self.session.execute(
            select(SyncCursor).where(
                SyncCursor.hub_id == self.hub_id,
                SyncCursor.connection_id == connection_id,
                SyncCursor.resource == resource,
            )
        )
        row = q.scalar_one_or_none()
        if row:
            row.cursor = cursor
            row.updated_at = datetime.now(UTC)
        else:
            self.session.add(
                SyncCursor(
                    hub_id=self.hub_id,
                    connection_id=connection_id,
                    resource=resource,
                    cursor=cursor,
                )
            )
        await self.session.flush()
