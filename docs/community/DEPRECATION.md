# Deprecation policy

Applies to public HTTP `/api/v1`, documented env vars, and documented CLI/scripts.

| Change | Rule |
|--------|------|
| Additive fields / endpoints | Allowed without major bump |
| Rename / remove / type break | Announce in CHANGELOG; keep old path or field **≥1 pilot or rc** tagged release; emit warning in docs/capabilities when possible |
| New major API | Introduce `/api/v{N}`; do not silently break `/api/v1` clients on the matrix |
| Experimental flags | May be removed without long window — must be labeled `experimental` in features.md |
| Secrets / auth | Never weaken fail-closed defaults in the name of compatibility |

Hub ↔ IDE: [contracts/HUB_IDE_CONTRACT.json](../contracts/HUB_IDE_CONTRACT.json) `expandContractPolicy`.

Russian: [DEPRECATION.ru.md](DEPRECATION.ru.md).
