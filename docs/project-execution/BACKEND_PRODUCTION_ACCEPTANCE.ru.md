# Приёмка backend production — промпт 03

**Русский** | [English](BACKEND_PRODUCTION_ACCEPTANCE.md)

Вердикт: **NOT READY FOR PRODUCTION** как shared multi-tenant SaaS. Допустим только **контролируемый dedicated-hub pilot** при принятии открытых P1 gaps.

| Итерация | SHA | Workflow |
|----------|-----|----------|
| 03a Auth RLS | `07dae91` | [50424909999](https://github.com/Ruvik1001/AI-HUB/actions/runs/50424909999) success |
| 03b Readyz + restore | `3c6aafc` | [50425440636](https://github.com/Ruvik1001/AI-HUB/actions/runs/50425440636) success |
| 03c ARQ + acceptance | `57478e2` | [50426030115](https://github.com/Ruvik1001/AI-HUB/actions/runs/50426030115) success |

## Матрица критериев

| Область | Статус | Доказательство | Открытый gap |
|---------|--------|----------------|--------------|
| Auth под fail-closed RLS (`aihub_app`) | VERIFIED | `get_db_hub_scoped`; `tests/test_auth_rls_postgres.py` | нет для dedicated |
| Production `/readyz` Redis+worker | VERIFIED | `tests/test_readyz_production.py` | soft escapes только break-glass |
| `/livez` независим | VERIFIED | тот же suite | — |
| MCP вне API process | PARTIAL | промпт 02 + unit | live kill NOT RUN |
| MCP SSRF / STDIO / circuit | PARTIAL | unit mcp_manager | container escape NOT RUN |
| Durable jobs | PARTIAL | unit + pg lease | worker kill chaos NOT RUN |
| Live ARQ enqueue без `AIHUB_SKIP_ARQ` | VERIFIED | `tests/test_arq_enqueue_live.py` + CI на `57478e2` | consume+restart NOT RUN |
| Restore drill | PARTIAL | CI marker + `0010_job_envelope` | полный dump + API smoke NOT RUN |
| Измеренные RPO/RTO | NOT_IMPLEMENTED | sample RTO marker DB | staging interval = RPO |
| Capacity / load | NOT_IMPLEMENTED | профили только определения | не заявлять N users |
| Shared multi-tenant SaaS | NOT_IMPLEMENTED | refuse без lab flag | — |

## Профили ёмкости (только определения)

Registered users, concurrent API sessions, WebSocket, agent jobs, MCP, artifact/integration jobs — каждый load-отчёт обязан указать hardware, DB size, workers, provider, rate limits и результаты. Иначе **claim запрещён**.

## Команды

См. EN-файл и [SERVICE_CATALOG.ru.md](SERVICE_CATALOG.ru.md).

## Решение

| Вопрос | Ответ |
|--------|-------|
| READY FOR PRODUCTION? | **Нет** |
| Pilot OK? | Dedicated hub + `aihub_app` + production readyz при принятии gaps DR/chaos |
