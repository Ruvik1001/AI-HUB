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

## Процесс

- Ветка от `main`
- Маленькие сфокусированные PR
- Тесты на затронутый срез
- Перед PR: `ruff check` и `pytest`
- **Не** коммитьте секреты, реальные `instances/*` и inventory с IP

## Коммиты

Кратко, в императиве, с акцентом на *зачем*. Пример: `feat(api): hard-stop chat when daily budget exceeded`.

При парной работе можно добавить:

```
Co-authored-by: GerardDugal <gerarddugal@users.noreply.github.com>
```

## Документация

Пользовательские docs — в `docs/`. Русские зеркала: `README.ru.md`, этот файл. Диаграммы Mermaid в Markdown; SVG/PNG — в `docs/assets/`.

## Поведение

Уважайте участников. Уязвимости — через private advisory, не в публичные issues с деталями эксплойта.
