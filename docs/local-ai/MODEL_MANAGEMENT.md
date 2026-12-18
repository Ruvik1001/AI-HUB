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

## Storage

- `/v1/storage`, cache clear, relocate (confirm required)
- Models never bundled in IDE or Runtime wheel packages
