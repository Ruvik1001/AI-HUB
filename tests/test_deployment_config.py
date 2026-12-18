"""Deployment / release config contracts."""

from __future__ import annotations

from pathlib import Path

import pytest
from ai_hub_worker.roles import KNOWN_ROLES, ROLE_TOOLS, resolve_role, select_functions

ROOT = Path(__file__).resolve().parents[1]


def test_runtime_dockerfile_and_profiles_exist():
    assert (ROOT / "deploy/docker/Dockerfile.runtime").is_file()
    assert (ROOT / "deploy/docker/docker-compose.yml").is_file()
    assert (ROOT / "deploy/docker/docker-compose.prod.yml").is_file()
    assert (ROOT / "deploy/docker/docker-compose.scale.yml").is_file()
    assert (ROOT / "deploy/.env.example").is_file()
    assert "POSTGRES_PASSWORD" in (ROOT / "deploy/.env.example").read_text(encoding="utf-8")
    assert "change-me" in (ROOT / "instances/_template/secrets.env.example").read_text(encoding="utf-8")


def test_ops_docs_present():
    for name in (
        "DEPLOYMENT.md",
        "UPGRADE_AND_ROLLBACK.md",
        "MIGRATIONS.md",
        "COMPATIBILITY_MATRIX.md",
        "RELEASE_CHECKLIST.md",
    ):
        assert (ROOT / "docs/operations" / name).is_file(), name


def test_worker_tools_role():
    assert ROLE_TOOLS in KNOWN_ROLES
    assert resolve_role("tools") == ROLE_TOOLS

    def run_task(): ...
    def extract_memory(): ...
    def recover_stale_tasks(): ...

    fns = select_functions([run_task, extract_memory, recover_stale_tasks], role=ROLE_TOOLS)
    assert [f.__name__ for f in fns] == ["run_task"]


def test_auto_migrate_env_default_documented():
    # factory reads AIHUB_AUTO_MIGRATE; default remain on for dev
    src = (ROOT / "apps/api/src/ai_hub_api/factory.py").read_text(encoding="utf-8")
    assert "AIHUB_AUTO_MIGRATE" in src
    prod = (ROOT / "deploy/docker/docker-compose.prod.yml").read_text(encoding="utf-8")
    assert 'AIHUB_AUTO_MIGRATE: "0"' in prod
    assert "migrate:" in prod


def test_migrate_cli_help():
    from ai_hub_core.__main__ import main

    with pytest.raises(SystemExit) as ei:
        main([])
    assert ei.value.code != 0  # required subcommand


def test_no_real_secrets_in_env_examples():
    text = (ROOT / "deploy/.env.example").read_text(encoding="utf-8")
    assert "sk-live" not in text.lower()
    assert "BEGIN PRIVATE KEY" not in text
    # fictional / placeholder only
    assert "change-me" in text or "example" in text.lower()


def test_dockerfile_non_root_user():
    for name in ("Dockerfile.api", "Dockerfile.worker", "Dockerfile.bot", "Dockerfile.runtime"):
        body = (ROOT / "deploy/docker" / name).read_text(encoding="utf-8")
        assert "10001" in body
        assert "USER aihub" in body or 'user: "10001:10001"' in body or "useradd --uid 10001" in body
