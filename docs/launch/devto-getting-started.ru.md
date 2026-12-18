# Черновик для Dev.to — build log: поднять AI Hub Factory локально

> Черновик. Без фейковых бенчмарков. Перед публикацией обновите ссылки на репозиторий.

## Заголовок

Я поднял self-hosted командный AI hub (FastAPI + Compose) — честный build log

## Текст

### Зачем

Нужно было одно место для чата, лёгкой помощи с кодом, доков и ops для крошечной команды — **self-hosted**, с бюджетами и без притворства, что MCP/tools «магически безопасны».

### Стек (как реализовано)

- API: модульный монолит FastAPI  
- Worker: ARQ + Redis  
- DB: PostgreSQL (Alembic)  
- Web: Next.js  
- Опционально: Telegram bot, VS Code extension, MCP (**beta**)

Не заявляем: pgvector-powered RAG из коробки, пакет LiteLLM Python везде, multi-tenant SaaS.

### Быстрый старт (проверьте на чистой машине)

```bash
git clone <YOUR_REPO>
cd AI-HUB
cp -r instances/_template instances/dev
cp instances/dev/secrets.env.example instances/dev/secrets.env
# отредактируйте hub.yaml + provider keys в secrets.env

./deploy/scripts/install.sh --instance dev
curl -s http://localhost:8000/health
curl -s http://localhost:8000/livez
curl -s http://localhost:8000/readyz
```

Если health degraded — сначала почините DB/Redis: `/health` проверяет их, а не «все продуктовые мифы».

### Доказать демо без театра

```bash
uv sync --all-packages
uv run python scripts/demo_scenarios.py --all
```

Это гоняет реальные pytest-модули для MCP chat, integrations, artifacts, ops incidents — см. `docs/demo/README.ru.md`.

### Что удивило

1. Честный product endpoint (`/api/v1/product/capabilities`) надёжнее прилагательных в README.  
2. Бэкап — `pg_dump` через `deploy/scripts/backup.sh`; restore требует `CONFIRM=YES` — не загадочный tarball.  
3. Ops remediation отказывает от произвольного shell; только allowlisted runbooks.

### Ограничения, которые не скрываю

- MCP — **beta**  
- Streaming chat не GA  
- RLS worker gap отслеживается как TD-001  
- Performance numbers не опубликованы (см. `docs/engineering/PERFORMANCE_BASELINE.md`)

### Фидбек приветствуется

Issues/discussions в репозитории. Security: только `SECURITY.md`.

### Теги

`opensource`, `fastapi`, `selfhosted`, `ai`, `devops`