#!/usr/bin/env python3
"""Diagnose Postgres tenancy / RLS / runtime role — never prints passwords or JWTs.

Usage:
  DATABASE_URL=postgresql+asyncpg://aihub_app:…@host/aihub \\
    uv run python scripts/diagnose_db_tenancy.py

Exit 0 if ok (or warnings only); exit 2 if errors.
"""

from __future__ import annotations

import asyncio
import json
import os

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


async def _main() -> int:
    url = os.getenv("DATABASE_URL") or os.getenv("AIHUB_PG_APP_URL")
    if not url:
        print(json.dumps({"ok": False, "error": "DATABASE_URL or AIHUB_PG_APP_URL required"}))
        return 2
    from ai_hub_core.db_preflight import redact_database_url, run_preflight

    eng = create_async_engine(url, pool_pre_ping=True)
    factory = async_sessionmaker(eng, expire_on_commit=False)
    try:
        async with factory() as session:
            report = await run_preflight(session, expect_app_role=True)
        out = report.to_public_dict()
        out["database_url_redacted"] = redact_database_url(url)
        print(json.dumps(out, indent=2, sort_keys=True))
        return 0 if report.ok else 2
    finally:
        await eng.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
