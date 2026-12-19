# Model Management

Handled by **Model Registry** inside Local Inference Runtime (`ai_hub_local_runtime.registry`).

## Catalog

- Schema `models.v1.json` under Runtime data dir
- Update via file or HTTPS allowlisted URL (SSRF-safe)
- Preview shows license / size / compatibility before install

## Install

- Requires explicit `confirm_install` (+ `confirm_license` when needed)
- Checksums verified; zip-slip / symlink / path traversal rejected
- User GGUF import via `/v1/models/user` with same gates

## Load / unload

- Residency Manager loads for inference; idle TTL + pressure eviction
- Cannot unload mid-generation (unless forced recovery)
- `POST /v1/models/{id}/load` and chat accept catalog ids such as `catalog/fixture-tiny`; Runtime maps them to the adapter ref (`fixture-tiny`) or the installed GGUF path
- IDE Local AI Manager **Load** calls the same endpoint; chat with model `local` still loads on demand

## Storage

- `/v1/storage`, cache clear, relocate (confirm required)
- Models never bundled in IDE or Runtime wheel packages
