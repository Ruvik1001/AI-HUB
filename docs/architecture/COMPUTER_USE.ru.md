# Computer-use MCP

Computer-use — opt-in локальный MCP-процесс на машине пользователя (`apps/computer-use/server.py`, JSON-RPC `POST /mcp`). Он не загружается внутрь Hub API.

- По умолчанию выключен. Bind только loopback (`127.0.0.1:8742`).
- Старт требует `--enable` и хотя бы один `--allow` с заголовком окна.
- Опасные tools (`click`, `type`, `key`, `scroll`) требуют `confirm: true`.
- Hub хранит grants в `computer_use_grants` после согласия и allowlist. Выполнение остаётся на рабочей станции.
- Audit: `~/.aihub/computer-use/audit.jsonl`.
- Kill switch: остановить процесс или отозвать grant.

Это управление своим ПК пользователя. Это не удалённое управление чужими машинами.
