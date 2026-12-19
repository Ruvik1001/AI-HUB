# Changelog

All notable changes are recorded here. Versions follow product honesty: **pilot** builds are not “GA”.

Format inspired by [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Production surfaces

- Per-user OpenAI-compatible providers with server-side secrets, LAN consent, and paired-node list/revoke
- Chat can route an owner turn to `user_provider_id` or a paired `local_device_id`
- Durable task wait (`POST /api/v1/tasks/{id}/wait`) and SSE monitor (`GET /api/v1/tasks/{id}/events`)
- Opt-in workstation computer-use MCP on loopback with grants, allowlist, confirm, and audit
- Runtime images rebased to Debian Trixie / `python:3.12-slim-trixie`; Trivy CRITICAL remains fail-closed
- Independent versions: Backend `0.3.2-pilot`, IDE `0.2.3-preview`, Extension `0.6.0`, Alembic `0011_user_providers`
- Hub web login, chat, and navigation chrome redesigned
- Worker heartbeat refreshes while the process is alive so `/readyz` stays healthy
- Local Runtime load/chat accept catalog ids with slashes and map them to the adapter model or installed GGUF path
- Preview GitHub Release attaches source archives and docker image tarballs in addition to GHCR digests

### Deployment kit

- Production Compose starts the worker after API `service_started` so `/readyz` can wait for the worker heartbeat without a startup deadlock
- Install/update wait for `/readyz`; preflight, plan, rollback, diagnostics, and disposable readiness smoke scripts added
- Pin PyAV to `14.2.0` so the API voice extra installs from manylinux wheels; `14.4.0` currently has sdist only and broke the production image build
- Disposable `/readyz` smoke retries while the endpoint is still 503 instead of parsing an empty curl body as JSON
- API seed fails closed when `hub.yaml` `hub_id` does not match `HUB_ID`, so RLS cannot reject the owner insert with a mismatched tenant

### Release engineering

- Independent versions: Backend `0.2.0-pilot`, IDE `0.1.0-preview`, Extension `0.5.4`, Local Runtime `0.1.0`, bundle schema `1`; Code-OSS `1.151.0` is the host pin
- Release workflow can push GHCR images by digest, refuses Stable/overwrite, and re-downloads release assets for checksum verification

### Added

- Community / OSS readiness (Prompt 22): `docs/community/*`, `MAINTAINERS.md`, CoC RU, good-first-issue template, `.devcontainer/`, `scripts/dev_check.*`, ADR index
- Hub↔IDE contract + E2E honesty (Prompt 21): `docs/contracts/HUB_IDE_CONTRACT.json`, capabilities `contract` block

### Security

- PostgreSQL RLS **fail-closed** (Alembic `0008`); runtime DB role `aihub_app` (NOSUPERUSER/NOBYPASSRLS); API/worker set `app.hub_id` per transaction; CI RLS suite
- Backup optional Fernet encryption + retention; DR/tenant isolation docs

### Added

- Production hardening report (`docs/releases/PRODUCTION_HARDENING_REPORT.md`)
- Release candidate pack (`docs/releases/`): gate matrix, security findings, known limitations, operations handover, compatibility matrix — recommendation **`READY_FOR_LIMITED_BETA`**
- Deployment profiles: local / single-node prod / multi-container scale Compose; unified non-root `Dockerfile.runtime` targets (api, worker, artifact, bot, migrate); controlled migrate job (`AIHUB_AUTO_MIGRATE=0`); backup checksums + restore drill; release workflow (SBOM/Trivy/metadata); ops docs `DEPLOYMENT.md`, `UPGRADE_AND_ROLLBACK.md`, `MIGRATIONS.md`, compatibility matrix + release checklist
- Operations plane (`packages/ops`): telemetry ingest, incident workflow L0–L4, allowlisted runbooks, kill switch, acceptance simulations
- Integration plane (`packages/integrations`): GitHub / Linear / Calendar / Meeting connectors + Alembic `0004`
- Artifact Factory package + DOCX/PPTX structural QA path
- Skills platform metadata / trust / eval hooks
- Public launch pack: feature matrix, SECURITY.md, demo scenarios, issue templates, release notes process

### Changed

- README / architecture stack wording: ModelRouter (OpenAI-compatible) — not claiming installed `litellm` or `pgvector` packages
- Health docs aligned to `/livez` / `/readyz` / `/health` as implemented
- Backup/restore docs aligned to `backup.sh` (pg_dump) + `restore.sh` (CONFIRM=YES)

### Security

- CI: gitleaks + pip-audit retained; extension typecheck/tests and prod compose config added to release gate

## [0.2.0-pilot] — 2026-12-18

Pilot tag corresponding to `GET /api/v1/product/capabilities` → `version: "0.2.0-pilot"`.

- Modular monolith: FastAPI API, ARQ worker, Next.js web, aiogram bot, VS Code extension `0.5.1`
- Hub-scoped auth (`hub_id`), JWT, budgets, structured SSH / Operator Mode
- MCP SDK v2 path in chat when grants exist (**beta**, not GA)
- Postgres Alembic migrations through `0005` (ops tables)

## [0.1.0] — prior

Initial factory scaffolding and Compose-per-hub install path.
