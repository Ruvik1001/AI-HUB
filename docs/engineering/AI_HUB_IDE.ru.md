# AI-HUB IDE (отдельный репозиторий)

Downstream Code - OSS живёт в **https://github.com/Ruvik1001/AI-HUB-IDE** — не внутри дерева этого монорепозитория.

**Локальный checkout (workspace components):**

```text
AI-HUB-COMPONENTS/
├── AI-HUB/       # этот репозиторий платформы
└── AI-HUB-IDE/   # downstream overlay Code-OSS
```

- Полного дерева vscode в `AI-HUB/` нет (по задумке).
- Расширение платформы для совместимых с stock VS Code хостов остаётся `apps/vscode-extension/` здесь.
- Дистрибутив IDE фиксирует SHA Code - OSS и бандлит/фиксирует сборку расширения AI-HUB; см. `AI-HUB-IDE/UPSTREAM` + `docs/`.