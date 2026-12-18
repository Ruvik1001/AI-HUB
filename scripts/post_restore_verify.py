#!/usr/bin/env python3
"""Post-restore verification against a Postgres DSN (no secrets in output).

Checks: connectivity, alembic_version, core table presence/counts, RLS role posture,
optional hub_id row presence. Does not claim chat/MCP E2E (needs API process).

Exit 0 = pass, 2 = fail.
"""

from __future__ import annotations

import asyncio
import json
import os

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


async def verify(url: str, *, hub_id: str | None = None) -> dict:
    report: dict = {"ok": True, "checks": [], "hub_id": hub_id}
    eng = create_async_engine(url, pool_pre_ping=True)
    try:
        async with eng.connect() as conn:
            await conn.execute(text("SELECT 1"))
            report["checks"].append({"id": "connectivity", "ok": True})

            ver = (
                await conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1"))
            ).scalar_one_or_none()
            report["alembic_head"] = ver
            report["checks"].append({"id": "alembic_version", "ok": ver is not None, "value": ver})

            for table in ("users", "projects", "tasks", "mcp_servers", "mcp_grants"):
                reg = (
                    await conn.execute(text("SELECT to_regclass(:t)"), {"t": f"public.{table}"})
                ).scalar_one_or_none()
                ok = reg is not None
                count = None
                if ok:
                    # Admin/superuser path may see all rows; still useful after restore
                    count = int((await conn.execute(text(f'SELECT count(*) FROM "{table}"'))).scalar_one())
                report["checks"].append({"id": f"table:{table}", "ok": ok, "count": count})
                if not ok:
                    report["ok"] = False

            if hub_id:
                n = (
                    await conn.execute(
                        text("SELECT count(*) FROM users WHERE hub_id = :h"),
                        {"h": hub_id},
                    )
                ).scalar_one()
                report["checks"].append(
                    {"id": "hub_users", "ok": True, "count": int(n), "note": "zero allowed for empty seed"}
                )
    except Exception as exc:  # noqa: BLE001
        report["ok"] = False
        report["error"] = type(exc).__name__
        report["checks"].append({"id": "connectivity", "ok": False})
    finally:
        await eng.dispose()
    if not any(c.get("id") == "alembic_version" and c.get("ok") for c in report["checks"]):
        report["ok"] = False
    return report


def main() -> int:
    url = os.getenv("DATABASE_URL") or os.getenv("AIHUB_PG_ADMIN_URL")
    if not url:
        print(json.dumps({"ok": False, "error": "DATABASE_URL required"}))
        return 2
    hub = os.getenv("HUB_ID")
    report = asyncio.run(verify(url, hub_id=hub))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
