# Maintainer release workflow

## Preconditions

1. `main` CI green (python + web + extension + compose jobs)
2. Feature matrix ([docs/features.md](../features.md)) matches `product/capabilities` and known debt
3. No secrets in tree (`gitleaks` in CI)
4. Alembic head applied on staging Postgres; backup taken via `deploy/scripts/backup.sh`
5. CHANGELOG `[Unreleased]` section reviewed and moved under a version heading

## Versioning

- **Authority:** root `VERSION` (product SemVer); `pyproject.toml` uses PEP 440 map (`scripts/check_version.py`); capabilities via `ai_hub_core.version`
- Channels: [CHANNELS.md](../releases/CHANNELS.md) (`pilot` / `rc` / `stable`)
- VS Code extension: `apps/vscode-extension/package.json` `version` (independent)
- Git tags: `v` + `VERSION` (e.g. `v0.2.0-pilot`)

**Signing / provenance:** see [SUPPLY_CHAIN.md](../releases/SUPPLY_CHAIN.md). Cosign remains **UNVERIFIED** until OIDC publish PASS — do not claim signed releases.

## Cut a release

```bash
# 1. Refresh quality baseline commands (record results in QUALITY_BASELINE.md)
uv run ruff check .
uv run pytest -q
cd apps/web && npm ci && npm run lint && npm run build
cd ../vscode-extension && npm ci && npm run typecheck && npm test

# 2. Update CHANGELOG.md — move Unreleased → version + date
# 3. Tag
git tag -a v0.2.0-pilot -m "pilot release"
# 4. Push tag when ready (maintainer only)
```

## Deploy / rollback

- Upgrade: `deploy/scripts/update.sh --instance <id>` after image/tag pull  
- DB: Alembic upgrades are forward-compatible first; destructive changes need an explicit migration note  
- Rollback: redeploy previous image tag; restore DB only with `CONFIRM=YES ./deploy/scripts/restore.sh backups/….sql.gz`  
- Health gate: `GET /livez`, `GET /readyz`, `GET /health` must show DB ok  

## Maintainer contacts

Until a public security mailbox is published, use **GitHub Security Advisories** on the repo and/or the repository owner account. Document any dedicated email here when available:

- Security reports: see [SECURITY.md](../../SECURITY.md)  
- Triage: GitHub Issues (bugs/features) + Discussions (design)

## Do not

- Ship with `LLM_MOCK=1` in production  
- Claim MCP GA, multi-tenant SaaS, or compliance badges  
- Hide open TD-001 / TD-002 / backup path footguns in launch posts  
