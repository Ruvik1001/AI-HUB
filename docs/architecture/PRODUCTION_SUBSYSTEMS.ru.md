# Подсистемы production

Целевая схема dedicated Hub и клиентов. Hub Compose — control plane. Local Runtime, PC bridge и computer-use MCP остаются на рабочей станции.

```mermaid
flowchart TB
  subgraph clients [Clients]
    IDE[AI_HUB_IDE]
    Ext[VSCode_Extension]
    Web[Web_UI]
    Bot[Telegram_Bot]
  end

  subgraph workstation [User_PC]
    Bridge[PC_Bridge_FS_exec]
    Runtime[Local_Runtime_loopback]
    CuMCP[Computer_use_MCP_opt_in]
  end

  subgraph server [Hub_server_Compose]
    API[api]
    Worker[worker]
    MCP[mcp_gateway]
    PG[(postgres_pgvector)]
    Redis[(redis)]
    WebC[web_optional]
    BotC[bot_optional]
    Migrate[migrate_oneshot]
  end

  IDE --> API
  Ext --> API
  Web --> API
  Bot --> API
  IDE --> Runtime
  Ext --> Bridge
  Ext --> CuMCP
  Bridge --> API
  Runtime --> API
  API --> PG
  API --> Redis
  API --> MCP
  Worker --> PG
  Worker --> Redis
  Worker --> API
  WebC --> API
  BotC --> API
  Migrate --> PG
```

## Поверхности

| Поверхность | Функции |
|-------------|---------|
| AI-HUB IDE | Чат Hub, Setup Wizard, diagnostics, Local AI Manager, detect/start Runtime, каталог и скачивание моделей, настройки BYO-провайдеров, wait/monitor задач |
| Расширение VS Code | Тот же чат Hub и PC bridge; работает на совместимых хостах |
| Web | Чат, проекты, задачи, модели оператора, per-user провайдеры, узлы, usage |
| Telegram | Чат, usage, operator, approvals. Ключи BYO не хранит |
| Local Runtime | Loopback `127.0.0.1:8741`: каталог, install, импорт GGUF, pairing, локальный inference, опциональный перевод промптов |
| PC bridge | Файлы + typed exec на ПК, ожидание Hub через poll/`wait_result` |
| Computer-use MCP | Opt-in screenshot/click/type/key/window на машине пользователя. По умолчанию выключен. Consent, allowlist, audit |

## Сервисы Hub Compose

| Сервис | Роль |
|--------|------|
| `postgres` | Основное хранилище + pgvector |
| `redis` | Очередь, heartbeat, lease |
| `migrate` | Одноразовый Alembic |
| `mcp-gateway` | Транспорт MCP для выданных серверов |
| `api` | HTTPS control plane, JWT, policy |
| `worker` | Durable jobs, Redis heartbeat |
| `web` | Опциональный профиль |
| `bot` | Опциональный профиль |

Local Runtime **не** входит в Compose.

## Wait и monitor

- `POST /api/v1/chat` по-прежнему блокирует один ход модели.
- Durable jobs: создать → enqueue → `GET /api/v1/tasks/{id}`.
- **wait**: `POST /api/v1/tasks/{id}/wait?timeout=` блокирует вызывающего до terminal state или timeout.
- **monitor**: создание сразу возвращает `job_id`; `GET /api/v1/tasks/{id}/events` стримит статус.

API не держит запрос на весь runtime скрипта на рабочей станции. Job живёт на worker/устройстве; API только ждёт или подписывается.

## Доверие

- Hub не считает вывод LLM/MCP авторитетом.
- Секреты BYO-провайдеров лежат в server-side vault, не в расширении и не в боте.
- LAN / self-hosted OpenAI-compatible URL требуют явного согласия. Metadata IP облака запрещены.
- Computer-use не выполняется внутри процесса API.
