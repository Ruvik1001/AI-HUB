"""FastAPI application factory."""
from __future__ import annotations

import asyncio
import os

from ai_hub_core.auth import hash_password
from ai_hub_core.config import SeedUser, get_settings
from ai_hub_core.db import Base, get_engine, init_db
from ai_hub_core.models import Role, User
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select


async def lifespan(app: FastAPI):
    settings = get_settings()
    from ai_hub_core.tenancy import assert_shared_topology_allowed, production_profile

    try:
        from ai_hub_integrations.task_handlers import ensure_handlers_registered

        ensure_handlers_registered()
    except Exception:  # noqa: BLE001
        pass

    assert_shared_topology_allowed(settings)

    try:
        engine = get_engine()
    except RuntimeError:
        init_db(settings)
        engine = get_engine()

    # Production: refuse wrong DATABASE_URL role before serving traffic
    if (
        settings.database_url.startswith("postgresql")
        and settings.enforce_app_db_role
        and production_profile()
        and os.getenv("AIHUB_SKIP_DB_ROLE_PREFLIGHT", "").lower() not in {"1", "true", "yes"}
    ):
        from ai_hub_core.db_preflight import assert_runtime_database_role

        await assert_runtime_database_role(settings.database_url, production=True)

    # Alembic is authoritative for Postgres. Production: run migrate job once
    # (AIHUB_AUTO_MIGRATE=0) so multiple API replicas never race destructive DDL.
    schema_mode = os.getenv("AIHUB_SCHEMA_MODE", "alembic").lower()
    auto_migrate = os.getenv("AIHUB_AUTO_MIGRATE", "1").lower() in {"1", "true", "yes"}
    if schema_mode == "alembic" and settings.database_url.startswith("postgresql"):
        if auto_migrate:
            from ai_hub_core.migrate import upgrade_head

            # DDL requires bootstrap superuser; runtime traffic uses aihub_app (RLS).
            migrate_url = (
                os.getenv("DATABASE_URL_ADMIN")
                or os.getenv("AIHUB_MIGRATE_DATABASE_URL")
                or settings.database_url
            )
            await asyncio.to_thread(upgrade_head, migrate_url)
    elif schema_mode == "create_all" or settings.database_url.startswith("sqlite"):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    elif schema_mode == "alembic" and not auto_migrate:
        pass  # schema applied by release migrate job
    else:
        raise RuntimeError(
            f"Unsupported schema mode {schema_mode!r} for {settings.database_url.split('://', 1)[0]}"
        )
    # Seed users from hub.yaml (owner + optional teammates)
    hub = settings.load_hub_config()
    if hub.hub_id != settings.hub_id:
        raise RuntimeError(
            f"hub.yaml hub_id {hub.hub_id!r} != HUB_ID {settings.hub_id!r}; "
            "set instances/<id>/hub.yaml hub_id to the Compose HUB_ID"
        )
    from ai_hub_core.db import _session_factory

    assert _session_factory
    async with _session_factory() as session:
        from ai_hub_core.rls import set_hub_rls

        await set_hub_rls(session, settings.hub_id)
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
                    hub_id=settings.hub_id,
                    email=seed.email,
                    password_hash=hash_password(pwd),
                    display_name=seed.display_name or seed.email.split("@")[0],
                    role=role,
                )
            )
        await session.commit()
    yield



def create_app() -> FastAPI:
    from ai_hub_core.version import product_version

    application = FastAPI(title="AI Hub Factory API", version=product_version(), lifespan=lifespan)
    settings0 = get_settings()
    from pathlib import Path

    from ai_hub_core.observability.alerts import ALERTS

    from ai_hub_api.middleware import CorrelationMiddleware

    alerts_path = Path(__file__).resolve().parents[4] / "ops" / "observability" / "alerts.yaml"
    # apps/api/src/ai_hub_api -> parents[4] = repo root when installed from workspace
    if not alerts_path.is_file():
        alerts_path = Path.cwd() / "ops" / "observability" / "alerts.yaml"
    if alerts_path.is_file():
        try:
            ALERTS.load_rules(alerts_path)
        except Exception:  # noqa: BLE001
            pass

    application.add_middleware(CorrelationMiddleware)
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
        computer_use,
        devices,
        health,
        integrations,
        mcp,
        memory,
        operator,
        ops,
        platform,
        prefs,
        product,
        projects,
        secrets,
        skills,
        tasks,
        telegram,
        usage,
        user_providers,
    )

    for mod in (
        health,
        auth,
        agents,
        skills,
        chat,
        memory,
        projects,
        tasks,
        user_providers,
        computer_use,
        mcp,
        integrations,
        ops,
        operator,
        usage,
        secrets,
        telegram,
        devices,
        prefs,
        platform,
        product,
    ):
        application.include_router(mod.router)

    # Stage 8: device.inference.chat — models stay on workstation Runtime
    from ai_hub_agents.device_gateway.handlers import handle_device_inference_chat
    from ai_hub_tasks.handlers import register_handler

    register_handler("device.inference.chat", handle_device_inference_chat)
    return application
