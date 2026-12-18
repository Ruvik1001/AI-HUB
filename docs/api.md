# API docs

Interactive OpenAPI is served by the running API:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

## Auth

1. `POST /api/v1/auth/register` or `POST /api/v1/auth/login`  
2. Send `Authorization: Bearer <access_token>` on subsequent calls  

## Honesty / health examples

```bash
curl -s http://localhost:8000/livez
curl -s http://localhost:8000/readyz
curl -s http://localhost:8000/health
curl -s -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/product/capabilities
```

## Major route groups

| Prefix | Purpose |
|--------|---------|
| `/api/v1/auth` | register / login / refresh |
| `/api/v1/chat` | sync chat (streaming not GA) |
| `/api/v1/mcp` | servers, grants, discover |
| `/api/v1/skills` | skills catalog |
| `/api/v1/integrations` | connectors / OAuth / webhooks |
| `/api/v1/ops` | incidents / runbooks / webhooks / simulate |
| `/api/v1/tasks` | durable tasks |
| `/api/v1/product` | capabilities + dashboard |

Contract-oriented tests live under `tests/test_*` (see CI integration subset). Russian index: [api.ru.md](api.ru.md).
