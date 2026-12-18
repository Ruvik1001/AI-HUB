# Release cadence (community)

| Channel | Cadence (intent) | Authority |
|---------|------------------|-----------|
| `pilot` / `main` | Continuous integration; tagged when useful | root `VERSION` |
| `rc` | As needed before a claimed stable | `VERSION` + CHANGELOG |
| `stable` | Only when release checklist + supply-chain gates PASS | [CHANNELS.md](../releases/CHANNELS.md) |

IDE and Platform ship **independently** while `/api/v1` holds — see [HUB_IDE_CONTRACT.json](../contracts/HUB_IDE_CONTRACT.json).

## Maintainer release checklist

Use [docs/operations/RELEASE_CHECKLIST.md](../operations/RELEASE_CHECKLIST.md) and [docs/engineering/RELEASE.md](../engineering/RELEASE.md). Condensed:

1. CI green; feature matrix matches capabilities  
2. CHANGELOG updated; no secrets in tree  
3. SBOM + checksums from release workflow artifacts  
4. Cosign: record **UNVERIFIED** unless OIDC publish evidence exists  
5. Compatibility matrix / contract JSON synced with IDE if client-facing  
6. Do not invent uptime, certifications, or customer logos  

**No SLA** for cut dates. Missed cadence is not a security incident.

Russian: [RELEASE_CADENCE.ru.md](RELEASE_CADENCE.ru.md).
