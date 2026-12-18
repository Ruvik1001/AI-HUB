# Черновик для Reddit — честный showcase проекта

> Один пост в релевантный subreddit (например r/selfhosted, r/LocalLLaMA, r/fastapi) **один раз**. Без crosspost-спама. Без affiliate-ссылок. Без прилагательных вроде «game-changing».

## Заголовок

[Project] AI Hub Factory — self-hosted командный AI hub (FastAPI/Compose). MCP beta, бюджеты, VS Code bridge. Ищу жёсткий фидбек.

## Текст

Привет — делюсь **self-hosted** проектом для маленькой команды (~5): один hub для chat continuum (Web/Telegram/VS Code), agents/skills, фабрика DOCX/PPTX, SaaS-интеграции и ops incident plane только с **allowlisted** remediation.

### Что работает сегодня (pilot / beta)

- Установка Compose на hub  
- JWT auth, scoping по hub_id, usage budgets  
- Чат с OpenAI-compatible провайдерами (или `LLM_MOCK` для тестов)  
- MCP **в чате при наличии grant** — помечено **beta**, не GA  
- Структурный QA артефактов; LibreOffice visual QA опционален  
- Ops: нормализация alerts → incident → evidence → потолки runbook L0/L1  

### Чего **нет** / что не заявляем

- Не multi-tenant cloud SaaS  
- Не SOC2/ISO certified  
- Нет выдуманных цифр cost/uptime  
- Streaming chat не GA  
- Worker RLS GUC — известный риск (задокументирован)  
- Performance baselines не публикуются как маркетинг  

### Воспроизведение

```text
docs/demo/README.ru.md
uv run python scripts/demo_scenarios.py --all
docs/features.ru.md
SECURITY.md
```

### Запрос

Хочу критику по: пробелам threat model, UX выдачи MCP grant, ясности split ops L0–L4 и всему в README, что ещё пахнет overclaim.

Готов отвечать на технические вопросы. Уязвимости — через SECURITY.md, не в публичных exploit-тредах.

---

**Не** вставляйте это в пять subreddit’ов в один день. Подстройте запрос под сообщество.