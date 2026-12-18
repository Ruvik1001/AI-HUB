#!/usr/bin/env python3
"""Lightweight durable-task load sketch (expand volumes as needed).

Usage (dev):
  AIHUB_ALLOW_INLINE_TASKS=1 AIHUB_SKIP_ARQ=1 \
    uv run python scripts/load_test_tasks.py --n 50 --tenants 5
"""

from __future__ import annotations

import argparse
import asyncio
import os
import time
import uuid

os.environ.setdefault("AIHUB_SKIP_ARQ", "1")
os.environ.setdefault("AIHUB_ALLOW_INLINE_TASKS", "1")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--tenants", type=int, default=3)
    args = parser.parse_args()

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import StaticPool

    import ai_hub_core.db as db_mod
    from ai_hub_core.auth import hash_password
    from ai_hub_core.db import Base
    from ai_hub_core.models import Role, User
    from ai_hub_tasks.service import TaskService

    eng = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    db_mod._engine = eng
    db_mod._session_factory = async_sessionmaker(eng, expire_on_commit=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    t0 = time.perf_counter()
    completed = 0
    async with db_mod._session_factory() as session:
        users = []
        for i in range(args.tenants):
            u = User(
                hub_id=f"hub{i}",
                email=f"load{i}@ex.com",
                password_hash=hash_password("password123"),
                display_name=f"u{i}",
                role=Role.OWNER,
            )
            session.add(u)
            users.append(u)
        await session.flush()
        for i in range(args.n):
            u = users[i % len(users)]
            svc = TaskService(session, u.hub_id, u.id)
            task = await svc.create(f"job-{i}", handler="echo", payload={"message": f"m{i}"})
            await svc.queue(task.id)
            done = await svc.run_inline(task.id, worker_id=f"load-{i}")
            if done and done.status == "completed":
                completed += 1
        await session.commit()
    elapsed = time.perf_counter() - t0
    print(
        {
            "n": args.n,
            "tenants": args.tenants,
            "completed": completed,
            "elapsed_sec": round(elapsed, 3),
            "throughput_per_sec": round(completed / elapsed, 2) if elapsed else 0,
        }
    )
    await eng.dispose()


if __name__ == "__main__":
    asyncio.run(main())
