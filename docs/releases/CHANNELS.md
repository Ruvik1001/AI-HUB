# Pre-release / release channels

| Channel | Product `VERSION` (SemVer) | Packaging PEP 440 (`pyproject`) | Who may run it | Claims allowed |
|---------|----------------------------|----------------------------------|----------------|----------------|
| **dev** | `main` / `0.0.0-dev` | `0.0.0.dev0` | Contributors | None (WIP) |
| **pilot** | `X.Y.Z-pilot` | `X.Y.Za0` | Self-hosted early adopters | Limited beta; see features.md |
| **rc** | `X.Y.Z-rc.N` | `X.Y.ZrcN` | Staging soak | Digests frozen; still not GA |
| **stable** | `X.Y.Z` | `X.Y.Z` | Production | **Only after** explicit GA + supply-chain PASS including signing policy |

Mapping is enforced by `scripts/check_version.py` + `scripts/pep440_map.py` (uv/PEP 440 reject SemVer `-pilot` labels).

Current authority: root `VERSION` = product channel label (API capabilities). Do not invent `stable` marketing while `VERSION` contains `-pilot`.
