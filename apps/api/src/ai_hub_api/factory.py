"""FastAPI application factory."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

from ai_hub_core.auth import hash_password
from ai_hub_core.config import SeedUser, get_settings
from ai_hub_core.db import Base, get_engine, init_db
from ai_hub_core.models import Role, User
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select


async def lifespan(app: FastAPI):
    settings = get_settings()
    try:
        engine = get_engine()
    except RuntimeError:
        init_db(settings)
        engine = get_engine()
    # Create tables for compose/dev (Alembic also available)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

        def _patch_schema(sync_conn) -> None:
            # Additive columns for existing prod DBs (create_all does not ALTER).
            sync_conn.exec_driver_sql(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS voice_reply_mode VARCHAR(16) DEFAULT 'mirror'"
            )
            sync_conn.exec_driver_sql(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS active_conversation_id UUID"
            )
            sync_conn.exec_driver_sql(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS preferred_model_tier VARCHAR(16) DEFAULT 'auto'"
            )
            sync_conn.exec_driver_sql(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS thinking_level VARCHAR(16) DEFAULT 'auto'"
            )

        await conn.run_sync(_patch_schema)
    # Seed users from hub.yaml (owner + optional teammates)
    hub = settings.load_hub_config()
    from ai_hub_core.db import _session_factory

    assert _session_factory
    async with _session_factory() as session:
        seeds = list(hub.seed_users)
        if hub.seed_owner_email and not any(s.email == hub.seed_owner_email for s in seeds):
            seeds.insert(
                0,
                SeedUser(
                    email=hub.seed_owner_email,
                    password_env="SEED_OWNER_PASSWORD",
                    role="owner",
                    display_name="Owner",
                ),
            )
        for seed in seeds:
            existing = await session.execute(
                select(User).where(User.hub_id == hub.hub_id, User.email == seed.email)
            )
            if existing.scalar_one_or_none() is not None:
                continue
            pwd = os.getenv(seed.password_env) or os.getenv("SEED_OWNER_PASSWORD", "changeme123")
            try:
                role = Role(seed.role)
            except ValueError:
                role = Role.MEMBER
            session.add(
                User(
                    hub_id=hub.hub_id,
                    email=seed.email,
                    password_hash=hash_password(pwd),
                    display_name=seed.display_name or seed.email.split("@")[0],
                    role=role,
                )
            )
        await session.commit()
    yield



def create_app() -> FastAPI:
    application = FastAPI(title="AI Hub Factory API", version="0.1.0", lifespan=lifespan)
    settings0 = get_settings()
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings0.cors_origins.split(",") if o.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from ai_hub_api.routers import (
        agents,
        auth,
        chat,
        devices,
        health,
        mcp,
        memory,
        operator,
        prefs,
        projects,
        secrets,
        tasks,
        telegram,
        usage,
    )

    for mod in (
        health,
        auth,
        agents,
        chat,
        memory,
        projects,
        tasks,
        mcp,
        operator,
        usage,
        secrets,
        telegram,
        devices,
        prefs,
    ):
        application.include_router(mod.router)
    return application
