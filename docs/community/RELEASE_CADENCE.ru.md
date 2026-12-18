# Каденция релизов (community)

| Channel | Каденция (intent) | Authority |
|---------|------------------|-----------|
| `pilot` / `main` | Continuous; теги по необходимости | root `VERSION` |
| `rc` | Перед заявленным stable | `VERSION` + CHANGELOG |
| `stable` | Только после checklist + supply-chain gates | [CHANNELS.md](../releases/CHANNELS.md) |

IDE и Platform выпускаются **независимо**, пока держится `/api/v1` — [HUB_IDE_CONTRACT.json](../contracts/HUB_IDE_CONTRACT.json).

Чеклист: [RELEASE_CHECKLIST.md](../operations/RELEASE_CHECKLIST.md), [RELEASE.md](../engineering/RELEASE.md). **SLA по датам нет.** Cosign — **UNVERIFIED**, пока нет OIDC evidence.

English: [RELEASE_CADENCE.md](RELEASE_CADENCE.md).
