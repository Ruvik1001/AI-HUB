"""Data ownership — which package may touch which tables.

Cross-module SQL against another owner's tables is forbidden.
Application code must call the owning package facade instead.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TableOwner:
    table: str
    owner_package: str
    notes: str = ""


# Tenancy glossary: installation / hub(=tenant) / project / user — see ai_hub_core.tenancy
# Source of truth for package table ownership (hub_id tenancy applies unless noted)
TABLE_OWNERS: tuple[TableOwner, ...] = (
    TableOwner("users", "ai_hub_core", "Identity"),
    TableOwner("audit_logs", "ai_hub_core", "Audit"),
    TableOwner("usage_records", "ai_hub_llm", "Model Gateway cost ledger"),
    TableOwner("projects", "ai_hub_projects", "Projects"),
    TableOwner("conversations", "ai_hub_channels", "Conversations"),
    TableOwner("messages", "ai_hub_channels", "Conversations"),
    TableOwner("tasks", "ai_hub_tasks", "Tasks"),
    TableOwner("task_outbox", "ai_hub_tasks", "Tasks"),
    TableOwner("task_inbox", "ai_hub_tasks", "Tasks"),
    TableOwner("mcp_servers", "ai_hub_mcp_manager", "MCP configs"),
    TableOwner("mcp_grants", "ai_hub_mcp_manager", "MCP authz"),
    TableOwner("memories", "ai_hub_memory", "Memory"),
    TableOwner("artifacts", "ai_hub_artifact_factory", "Artifacts metadata"),
)


def owner_for(table: str) -> str | None:
    for row in TABLE_OWNERS:
        if row.table == table:
            return row.owner_package
    return None


def allowed_accessor(table: str, package: str) -> bool:
    """Owner + ai_hub_core migrations may touch; apps compose via facades."""
    owner = owner_for(table)
    if owner is None:
        return True  # unknown — not enforced yet
    if package == owner:
        return True
    if package == "ai_hub_core" and table in {"users", "audit_logs"}:
        return True
    # Alembic lives under core — schema migrations are an exception
    if package == "ai_hub_core":
        return True
    return False
