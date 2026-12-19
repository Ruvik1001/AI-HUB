"""PostgreSQL hub RLS context helpers.

``set_config(..., is_local=True)`` scopes ``app.hub_id`` to the current transaction
so pooled connections do not leak tenant context after commit/rollback.

Fail-closed policy (migration 0008): missing/empty ``app.hub_id`` matches no rows.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class RlsContextError(RuntimeError):
    """Hub RLS GUC could not be established on a PostgreSQL session."""


async def set_hub_rls(session: AsyncSession, hub_id: str) -> None:
    """Set transaction-local ``app.hub_id``. No-op on non-Postgres dialects.

    Raises:
        RlsContextError: empty hub_id, or Postgres set_config failure.
        ValueError: hub_id empty/whitespace.
    """
    hub = (hub_id or "").strip()
    if not hub:
        raise ValueError("hub_id required for RLS context")
    bind = session.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return
    try:
        await session.execute(
            text("SELECT set_config('app.hub_id', :hub, true)"),
            {"hub": hub},
        )
    except Exception as exc:  # noqa: BLE001 — surface as hard failure
        raise RlsContextError(f"failed to set app.hub_id: {type(exc).__name__}") from exc


async def clear_hub_rls(session: AsyncSession) -> None:
    """Clear transaction-local hub GUC (Postgres only)."""
    bind = session.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return
    await session.execute(text("SELECT set_config('app.hub_id', '', true)"))


async def current_hub_rls(session: AsyncSession) -> str | None:
    """Return current ``app.hub_id`` or None if unset/empty. None on non-Postgres."""
    bind = session.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return None
    row = await session.execute(
        text("SELECT NULLIF(current_setting('app.hub_id', true), '')")
    )
    val = row.scalar_one_or_none()
    return str(val) if val else None


# Tenant-owned tables that must carry hub_isolation (keep in sync with 0008).
RLS_HUB_TABLES: tuple[str, ...] = (
    "users",
    "audit_logs",
    "conversations",
    "messages",
    "usage_records",
    "memory_items",
    "projects",
    "tasks",
    "task_outbox",
    "task_inbox",
    "mcp_servers",
    "mcp_grants",
    "device_sessions",
    "integration_connections",
    "webhook_events",
    "sync_cursors",
    "ops_incidents",
    "ops_telemetry_events",
    "user_providers",
    "computer_use_grants",
)

# Non-superuser role used by API/worker (superuser bypasses RLS even with FORCE).
APP_DB_ROLE = "aihub_app"
