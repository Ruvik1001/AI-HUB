# Compatibility matrix

| Hub release | Min Postgres | Redis | Alembic head (package) | API auto-migrate | Notes |
|-------------|--------------|-------|--------------------------|------------------|-------|
| 0.2.x-pilot | 16 (+pgvector image) | 7.x | as tagged in release notes | prod: off | Compose prod/scale |
| main (dev) | 16 | 7.x | workspace head | on | Local compose |

## Client surfaces

| Client | Compatible API |
|--------|----------------|
| Web (same release) | `/api/v1` |
| VS Code extension 0.5.x | `/api/v1` JWT |
| Telegram bot (same release) | internal bot secret + API |

## Image promotion

Staging and production **must** run the identical image digest for each process (`api`, `worker`, `migrate`, `artifact`, `web`). Tags are mutable labels only; digests are the promotion unit.
