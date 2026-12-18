# Локальный запуск

## Только API (dev)

```bash
uv sync
uv run uvicorn ai_hub_api.main:app --reload --port 8000
curl http://localhost:8000/health
```

## Compose (нужен Docker)

```bash
cd deploy/docker
docker compose up -d --build postgres redis api
./../scripts/healthcheck.sh --instance dev
```

По умолчанию mock LLM: `LLM_MOCK=1`.
