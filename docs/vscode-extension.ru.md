# VS Code extension (AI Hub Factory)

Sidebar-чат + PC bridge. Контракты backend и `/api/v1/devices/jobs/*` не менялись.

## Поддерживаемые ОС

| ОС | Статус |
|----|--------|
| **Windows** | Поддерживается (PowerShell) |
| **Linux** | Поддерживается (bash/sh) |
| **macOS** | Не в allowlist `package.json` — экспериментально |

Нужны VS Code `^1.90.0`, trusted workspace для `local_*`, доступный Hub API.

Версия extension = `package.json` (`src/version.ts`) — та же строка уходит в device metadata (**0.5.1**).

Webview: CSP nonce, ассеты в `media/webview/`, Markdown с санитизацией, tool cards, agent select, overflow-меню, attachment chip. Токены и пароли invite/issue **не** в DOM — только clipboard.

Busy / Stop / Retry вокруг chat POST (SSE streaming — когда появится API). Host e2e (`@vscode/test-electron`) и TreeViews проектов/MCP — follow-up.

Подробности (EN): [vscode-extension.md](vscode-extension.md).
