# Compatibility matrix

Independent versions: Backend `0.3.2-pilot`, IDE `0.2.3-preview`, Extension `0.6.0`, Local Runtime `0.1.0`, bundle schema `1`. Code-OSS pin `1.151.0` is the host engine, not the IDE product version. Alembic head `0011_user_providers`. SoT: [contracts/HUB_IDE_CONTRACT.json](../contracts/HUB_IDE_CONTRACT.json).

| Hub release | Min Postgres | Redis | Alembic head (package) | API auto-migrate | Upgrade from (N=1) | Notes |
|-------------|--------------|-------|--------------------------|------------------|--------------------|-------|
| 0.3.x-pilot | 16 (+pgvector image) | 7.x | `0011_user_providers` | prod: off | previous 0.2.x-pilot RC | Compose prod/scale |
| main (dev) | 16 | 7.x | workspace head | on | n/a | Local compose |
| older than N−1 | — | — | — | — | **unsupported** | backup restore + forward-fix |

See also [releases/COMPATIBILITY_MATRIX.md](../releases/COMPATIBILITY_MATRIX.md), [contracts/HUB_IDE_CONTRACT.json](../contracts/HUB_IDE_CONTRACT.json), [CHANNELS.md](../releases/CHANNELS.md), [SUPPLY_CHAIN.md](../releases/SUPPLY_CHAIN.md).

## Client surfaces

| Client | Compatible API |
|--------|----------------|
| Web (same release) | `/api/v1` |
| VS Code / AI-HUB extension `0.6.0` (prev `0.5.4` best-effort) | `/api/v1` JWT SecretStorage |
| Telegram bot (same release) | internal bot secret + API |

## IDE host pin (tested)

Code-OSS upstream `1.151.0` / SHA `b0a88f1ae0e77a6c2f8c67a67ff4f514ab307a97` / Node `24.22.3` / Electron `43.8.13` — see IDE `UPSTREAM` and contract JSON.

## Image promotion

Staging and production **must** run the identical image digest for each process (`api`, `worker`, `migrate`, `artifact`, `web`). Tags are mutable labels only; digests are the promotion unit.
