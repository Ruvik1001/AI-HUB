# Политика deprecation

Для публичного HTTP `/api/v1`, документированных env и CLI/scripts.

| Change | Rule |
|--------|------|
| Additive | OK без major bump |
| Rename / remove / type break | CHANGELOG; старый путь/поле **≥1 pilot или rc**; warning в docs/capabilities где возможно |
| New major API | `/api/v{N}`; не ломать silently `/api/v1` |
| Experimental | Можно убрать без длинного окна — только если в features.md как `experimental` |
| Secrets / auth | Не ослаблять fail-closed ради совместимости |

Hub ↔ IDE: [HUB_IDE_CONTRACT.json](../contracts/HUB_IDE_CONTRACT.json).

English: [DEPRECATION.md](DEPRECATION.md).
