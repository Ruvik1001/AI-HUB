# Архитектура

AI Hub Factory — **модульный монолит**: один Compose-стек на инстанс хаба, Python-пакеты по доменам, отдельные процессы только где нужно (API, worker, bot, web, LiteLLM).

## Обзор

```mermaid
flowchart TB
  subgraph factory [Factory_Git_Repo]
    code[apps_packages_deploy]
    templates[instances_templates]
    ansible[ansible_playbooks]
  end

  subgraph localMachine [User_Machine]
    vscode[VSCode_Extension]
    localMcp[Local_Workspace_MCP]
    localCode[Local_Project_Files]
  end

  subgraph instance [One_Hub_Instance]
    web[Next.js_Web]
    api[FastAPI_API]
    worker[ARQ_Worker]
    tg[aiogram_Bot]
    litellm[LiteLLM_Gateway]
    pg[(PostgreSQL_pgvector)]
    redis[(Redis)]
    mcp[MCP_manager_experimental]
  end

  factory -->|"install.sh / ansible"| instance
  vscode -->|"HTTPS_API_minimal_context"| api
  localMcp --> localCode
  vscode --> localMcp
  api -->|"tool_call_via_user_session"| localMcp
  web --> api
  tg --> api
  api --> litellm
  api --> pg
  api --> redis
  worker --> pg
  worker --> redis
  worker --> litellm
  api --> mcp
  worker --> mcp
```

![Architecture overview](assets/architecture.svg)

## Изоляция

| Уровень | Механизм |
|---|---|
| Инстанс хаба | Отдельный Compose-проект, volumes, `.env`, порты |
| Пользователи Shared | `hub_id` + user; фильтры / RLS |
| Dedicated | `HUB_MODE=dedicated`, один owner |
| Секреты | `instances/<id>/secrets.env` — не в Git |
| Локальный код | На машине пользователя; Hub получает только минимальный контекст |

## Пакеты

| Package | Responsibility |
|---|---|
| `core` | config, db, auth, tenancy, audit |
| `llm` | клиент моделей, tiers, бюджеты, usage |
| `memory` | memory + Working Profile |
| `mcp_manager` | API servers/grants/invoke; STDIO runtime opt-in (`experimental`) |
| `skills` / `agents` | каталоги, tools, playbooks |
| `projects` / `tasks` | проекты + FSM задач |
| `channels` | continuum Web ↔ Telegram ↔ VS Code |
| `privacy` | redaction, path allowlists |
| `voice` | STT/TTS |

См. также: [request-flow.ru.md](request-flow.ru.md), [agents.ru.md](agents.ru.md), [deploy.ru.md](deploy.ru.md), [privacy.ru.md](privacy.ru.md), [cost.ru.md](cost.ru.md).
