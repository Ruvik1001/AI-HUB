# Runbook: rate limit провайдера

**Алерт:** `provider_rate_limited`  
**Симптомы:** растёт `aihub_provider_rate_limits_total`; чат/задачи повторяются с 429.

## Триаж

1. Определить метку `provider` (никогда tenant id в метриках).
2. Убедиться, что retries ограничены (`next_run_at` / dead_letter).
3. Проверить rollup cost/token на неожиданный flood.

## Mitigate

- Снизить concurrency / tier модели для некритичного трафика.
- Распределить нагрузку по провайдерам, если настроено.
- Если flood от одного tenant — лимиты concurrency задач tenant (документ jobs recovery).