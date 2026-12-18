# Аудит сервисной архитектуры (Prompt 24)

Канон: [SERVICE_ARCHITECTURE_AUDIT.md](SERVICE_ARCHITECTURE_AUDIT.md).

**AS-IS:** модульный монолит; API/worker/bot/web/migrate; MCP/агенты/артефакты в основном **in-process API**. Jobs: Postgres SoT + Redis/ARQ delivery. «~5 users» — starter в docs, не census-cap в коде.

**Prompt 24:** изоляция handler↔role, resilience primitives, docs/markers. Полный MCP microservice / measured 1000 VU / live chaos — **не заявлены**.
