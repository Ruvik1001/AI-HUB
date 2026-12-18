# Участие в разработке

Спасибо за вклад в AI Hub Factory.

## Окружение

1. Python 3.12+ и [uv](https://github.com/astral-sh/uv)
2. Node.js 20+
3. Docker Compose

```bash
uv sync
uv run pytest
cd apps/web && npm install && npm run lint
```

## Ветки

- Основная ветка: **`main`** (стабильная / к релизу)
- Работайте в тематической ветке: `feat/…`, `fix/…`, `docs/…`, `chore/…`
- Ветки короткоживущие; перед PR подтяните актуальный `main`
- Не пушьте в `main` черновики AI-планов, личные промпты и секреты

## Pull request

- Один сфокусированный набор изменений (лучше маленькие PR)
- Опишите **зачем** и как проверить
- Тесты на затронутый срез
- Перед открытием: `ruff check` и `uv run pytest` (и lint web, если трогали `apps/web`)
- **Не** коммитьте:
  - секреты, реальные `instances/*`, inventory с IP
  - AI-черновики (`.cursor/` plans, `*.plan.md`, личные промпты)
- Ссылайтесь на Issues / Discussions по теме
- Maintainers могут squash-merge — заголовок PR должен быть понятен в истории

## Обсуждения

- **GitHub Discussions** — дизайн, RFC, вопросы «а стоит ли…?»
- **Issues** — конкретные баги и принятые задачи (или записи в `docs/audit/`)
- Уязвимости — только private advisory / контакт maintainers, без публичных деталей эксплойта

## Коммиты

Кратко, в императиве, с акцентом на *зачем*. Пример: `feat(api): hard-stop chat when daily budget exceeded`.

## Документация

Docs — в `docs/`. Русские зеркала: `README.ru.md`, этот файл. Диаграммы Mermaid в Markdown; ассеты — в `docs/assets/`. Полный индекс: [README.md](README.md#documentation-index).

## Поведение

См. [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Уважайте участников.
