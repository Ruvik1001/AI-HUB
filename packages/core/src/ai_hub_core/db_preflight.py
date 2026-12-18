"""Preflight checks for Postgres tenancy / RLS / runtime role (no secrets in output)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from ai_hub_core.rls import APP_DB_ROLE, RLS_HUB_TABLES

_FAIL_OPEN_SNIPPETS = (
    "IS NULL",
    "current_setting('app.hub_id', true) IS NULL",
)


@dataclass
class PreflightIssue:
    code: str
    severity: str  # error | warning
    message: str


@dataclass
class PreflightReport:
    ok: bool
    database: str | None = None
    current_user: str | None = None
    issues: list[PreflightIssue] = field(default_factory=list)
    tables_checked: list[str] = field(default_factory=list)
    role_flags: dict[str, Any] = field(default_factory=dict)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "database": self.database,
            "current_user": self.current_user,
            "role_flags": self.role_flags,
            "tables_checked": self.tables_checked,
            "issues": [{"code": i.code, "severity": i.severity, "message": i.message} for i in self.issues],
        }


def redact_database_url(url: str) -> str:
    """Strip password from DSN for logs/diagnostics."""
    try:
        u = urlparse(url)
        host = u.hostname or ""
        port = f":{u.port}" if u.port else ""
        db = (u.path or "").lstrip("/")
        user = u.username or ""
        return f"{u.scheme}://{user}:***@{host}{port}/{db}"
    except Exception:  # noqa: BLE001
        return "postgresql://***"


def dsn_username(url: str) -> str | None:
    try:
        return urlparse(url).username
    except Exception:  # noqa: BLE001
        return None


async def run_preflight(
    session: AsyncSession,
    *,
    expect_app_role: bool = True,
    require_force: bool = True,
) -> PreflightReport:
    """Inspect current DB session for RLS/role posture. Never returns secrets."""
    report = PreflightReport(ok=True)
    bind = session.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        report.issues.append(
            PreflightIssue("not_postgres", "warning", "Preflight RLS checks apply to PostgreSQL only")
        )
        return report

    db = (await session.execute(text("SELECT current_database()"))).scalar_one()
    user = (await session.execute(text("SELECT current_user"))).scalar_one()
    report.database = str(db)
    report.current_user = str(user)

    flags = (
        await session.execute(
            text(
                """
                SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb
                FROM pg_roles WHERE rolname = current_user
                """
            )
        )
    ).one_or_none()
    if flags:
        report.role_flags = {
            "rolsuper": bool(flags[0]),
            "rolbypassrls": bool(flags[1]),
            "rolcreaterole": bool(flags[2]),
            "rolcreatedb": bool(flags[3]),
        }
        if expect_app_role:
            if user != APP_DB_ROLE:
                report.ok = False
                report.issues.append(
                    PreflightIssue(
                        "wrong_runtime_role",
                        "error",
                        f"Runtime user is {user!r}; expected {APP_DB_ROLE!r} (migrate/bootstrap role must not serve traffic)",
                    )
                )
            if flags[0] or flags[1]:
                report.ok = False
                report.issues.append(
                    PreflightIssue(
                        "privileged_role",
                        "error",
                        "Runtime role must be NOSUPERUSER and NOBYPASSRLS",
                    )
                )

    for table in RLS_HUB_TABLES:
        reg = (
            await session.execute(text("SELECT to_regclass(:t)"), {"t": f"public.{table}"})
        ).scalar_one_or_none()
        if reg is None:
            continue
        report.tables_checked.append(table)
        meta = (
            await session.execute(
                text(
                    """
                    SELECT c.relrowsecurity, c.relforcerowsecurity, pg_get_userbyid(c.relowner)
                    FROM pg_class c
                    WHERE c.oid = to_regclass(:t)
                    """
                ),
                {"t": f"public.{table}"},
            )
        ).one()
        rls_on, force_on, owner = bool(meta[0]), bool(meta[1]), str(meta[2])
        if not rls_on:
            report.ok = False
            report.issues.append(
                PreflightIssue("rls_disabled", "error", f"{table}: ROW LEVEL SECURITY not enabled")
            )
        if require_force and not force_on:
            report.ok = False
            report.issues.append(
                PreflightIssue("rls_not_forced", "error", f"{table}: FORCE ROW LEVEL SECURITY missing")
            )
        if owner == APP_DB_ROLE:
            report.ok = False
            report.issues.append(
                PreflightIssue(
                    "app_owns_table",
                    "error",
                    f"{table}: owned by {APP_DB_ROLE} — table owner must be migration/bootstrap role",
                )
            )
        pol = (
            await session.execute(
                text(
                    """
                    SELECT pg_get_expr(polqual, polrelid), pg_get_expr(polwithcheck, polrelid)
                    FROM pg_policy
                    WHERE polname = 'hub_isolation' AND polrelid = to_regclass(:t)
                    """
                ),
                {"t": f"public.{table}"},
            )
        ).one_or_none()
        if pol is None:
            report.ok = False
            report.issues.append(
                PreflightIssue("policy_missing", "error", f"{table}: hub_isolation policy missing")
            )
            continue
        using_expr, check_expr = (pol[0] or ""), (pol[1] or "")
        combined = f"{using_expr}\n{check_expr}".upper()
        if "IS NOT NULL" not in combined:
            report.ok = False
            report.issues.append(
                PreflightIssue("policy_not_fail_closed", "error", f"{table}: policy missing IS NOT NULL guard")
            )
        # Fail-open pattern: OR … IS NULL on the GUC
        if re.search(r"OR\s+NULLIF\s*\(\s*CURRENT_SETTING\s*\(\s*'APP\.HUB_ID'", combined) or (
            "OR" in combined and "CURRENT_SETTING" in combined and "IS NULL" in combined
        ):
            # Narrow: only flag if IS NULL appears as permissive OR on setting
            if "IS NULL" in combined and "IS NOT NULL" in combined and " OR " in combined:
                # Heuristic: fail-open policies OR the null setting
                if "OR NULLIF(CURRENT_SETTING" in combined.replace(" ", "") or "ORNULLIF(CURRENT_SETTING" in combined.replace(
                    " ", ""
                ):
                    report.ok = False
                    report.issues.append(
                        PreflightIssue(
                            "policy_fail_open",
                            "error",
                            f"{table}: permissive NULL GUC bypass detected in policy",
                        )
                    )

    return report


async def assert_runtime_database_role(database_url: str, *, production: bool) -> PreflightReport:
    """Connect as configured URL and fail closed if role is wrong in production."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    eng: AsyncEngine = create_async_engine(database_url, pool_pre_ping=True)
    factory = async_sessionmaker(eng, expire_on_commit=False)
    try:
        async with factory() as session:
            report = await run_preflight(session, expect_app_role=True)
        if production and not report.ok:
            raise RuntimeError(
                "DB preflight failed (production): "
                + "; ".join(f"{i.code}:{i.message}" for i in report.issues if i.severity == "error")
            )
        user = dsn_username(database_url)
        if production and user and user != APP_DB_ROLE and user != "aihub_app":
            raise RuntimeError(
                f"DATABASE_URL user {user!r} is not {APP_DB_ROLE!r}; "
                "use DATABASE_URL_ADMIN only for migrate commands"
            )
        return report
    finally:
        await eng.dispose()
