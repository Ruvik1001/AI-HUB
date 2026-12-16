# Local run cookbook

## API only (dev)

```bash
uv sync
uv run uvicorn ai_hub_api.main:app --reload --port 8000
curl http://localhost:8000/health
```

## Compose (Docker Desktop required)

```bash
cd deploy/docker
docker compose up -d --build postgres redis api
./../scripts/healthcheck.sh --instance dev
```

Default mock LLM: `LLM_MOCK=1`.
