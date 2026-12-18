# Model Registry & Installer (Stage 5)

Inside Local Inference Runtime: `ai_hub_local_runtime.registry`.

## Catalog

- Seed JSON: `data/catalog/models.v1.json` (copied into data dir on first run)
- **Not** a hardcoded Python list of model names — update via file or allowlisted HTTPS URL
- Categories: recommended, compact, general, coding, reasoning, structured, classification, extraction, user

## Compatibility

| Adapter | Formats |
|---------|---------|
| `fixture` | `remote_api` (built-in) |
| `ollama` | `remote_api` (Ollama library) |
| `llamacpp` | `gguf` |

Unknown/unsupported formats are refused. No shell install scripts.

## Safe install

HTTPS (+ loopback HTTP for tests), host allowlist, SHA-256, size caps, zip/tar slip + symlink rejection, disk space check, cancel, resume (Range), atomic READY marker, partial cleanup, concurrent install lock, license/`confirm_install` gates, busy-model delete guard.

## API

- `GET /v1/models/catalog`, `GET /v1/models/preview/{id}`
- `POST /v1/models/install`, `POST /v1/models/user`, `DELETE /v1/models/{id}`
- `GET /v1/storage`, `POST /v1/storage/cache/clear`, `POST /v1/storage/relocate`
- `POST /v1/models/catalog/update`

Russian: [MODEL_REGISTRY.ru.md](MODEL_REGISTRY.ru.md).
