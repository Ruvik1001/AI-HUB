# Как подключаться и пользоваться AI Hub

**Hub:** Shared для команды (развёрнут)  
**API:** `http://203.0.113.10:8100`  
**Telegram:** `@YOUR_HUB_BOT` (только allowlist)  
**Web:** можно поднять профилем `web` на этом же хосте (диск свободный ~47 ГБ).  
**Было:** `203.0.113.11` (Jenkins) — API/bot там остановлены после миграции.

> Секреты и пароли не храните в чатах. После выдачи в чате — смените пароль при первой возможности.

## 1. Вход в Web / API

Учётные записи создаются при старте:

| Email | Роль |
|---|---|
| `owner@example.com` | owner |
| `admin@example.com` | admin |

Пароль — тот, что задан при развёртывании (`SEED_*` в `secrets.env`).

Логин API:

```bash
curl -s -X POST http://203.0.113.10:8100/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"owner@example.com\",\"password\":\"YOUR_PASSWORD\"}"
```

Дальше: `Authorization: Bearer <access_token>`.

Health: `GET http://203.0.113.10:8100/health`

## 2. Режимы (как в Cursor)

В чате / UI выбирайте:

- **Ask** — вопросы, без правок (дешёвая модель)
- **Plan** — план без применения
- **Agent** — исполнение
- **Debug** — разбор ошибок
- **Multitask** — несколько длинных задач

Плюс узкие агенты (`hotfix`, `architect`, `docs_gost`, …) или **Авто**.

## 3. Telegram

1. Войдите в Web/API.
2. Получите link-code (endpoint `/api/v1/channels/telegram/link-code` или Settings).
3. В боте: `/link <code>`.
4. Пишите боту — история общая с Web.

**Allowlist:** сейчас только Telegram ID `0000000000` (@example_user).  
Добавить коллегу: в `hub.yaml` → `telegram_allowed_user_ids` + перезапуск bot, и выдать ему link-code.

Команда `/balance` — остатки провайдеров (RouterAI credits).

### Голос (ГС)

- **STT:** faster-whisper (локально, без облака) — присылайте голосовые.
- **TTS:** Piper (`ru_RU-dmitri-medium`) — ответы голосом.
- `/voice mirror` (по умолчанию) — ответит ГС, если вы прислали ГС.
- `/voice on` — всегда голосом (+ текст).
- `/voice off` — только текст.
- Разово в тексте: «ответь голосом» или «ответь текстом».
- Первое распознавание/озвучка может занять минуту (скачивание моделей).

### Кросс-платформа и чаты

Один Hub-пользователь = Web (логин) + Telegram (`/link`) + VS Code (токен).

| Общее на пользователя | Своё на чат (тред) |
|---|---|
| Knowledge, Working Profile, бюджеты | Горячее окно, rolling summary, сообщения |

Предметные чаты (как треды с агентом):

- TG: `/chats`, `/chat new Расклад`, `/chat jenkins`, `/chat delete [имя]`, `/new Тема`
- TG знания: `/memory`, `/memory delete <key|текст>`
- Web/API: `POST/GET /api/v1/conversations`, `DELETE /api/v1/conversations/{id}`, `conversation_id` в `/chat`

### Память и контекст

1. **Горячее окно** (~12 реплик **текущего чата**).
2. Overflow → nano-суммаризация **этого чата** + durable **knowledge** (общие).
3. Разовое (погода и т.п.) в summary не копится.
4. Лог сообщений не удаляется.

`/memory` — summary активного чата + knowledge; `/memory расклад` — поиск знаний.

### Owner-управление из Telegram

Только роль **owner** (ваш аккаунт):

| Команда | Действие |
|---|---|
| `/usage [дней]` | сводка spend + CSV-файл |
| `/active` | список активных запросов (id, кто, сколько сек) |
| `/abort <id\|all>` | экстренно прервать запрос(ы) |
| `/lock [причина]` | стоп для всех + abort активных |
| `/unlock` | снять блок **с того же аккаунта**, что залочил |
| `/unlock force` | снять блок любым owner (аварийно) |

Пока Hub locked — чат/ГС для всех (включая Web) отвечают 423, пока owner не сделает `/unlock`.

## 4. Operator Mode (опасные функции)

На этом хабе разрешён ролям **owner / admin / member**.

1. В Web: Settings → Enable Operator Mode (повторный ввод пароля).
2. Или `POST /api/v1/operator/enable` с `{ "password": "...", "ttl_minutes": 60 }`.
3. Сессия с TTL, всё пишется в audit.

Используйте только на своих / явно разрешённых системах.

## 5. Бюджеты и остатки

- Hub usage: `GET /api/v1/usage/summary`
- Export: `GET /api/v1/usage/export?fmt=csv&days=30`
- Provider balances: `GET /api/v1/providers/balances`

RouterAI: баланс через API credits.  
QCode: смотрите кабинет https://qcode.cc (в Hub — статус «configured»).

## 6. VS Code

1. Установите расширение из `apps/vscode-extension`.
2. Укажите URL API и токен.
3. Привяжите workspace — код остаётся локально (privacy-first).

## 7. Модели

- Повседневные Ask/Plan/hotfix → **RouterAI** (дешевле).
- Coding / strong → приоритет **QCode**, fallback RouterAI.

Ключи только в `instances/team/secrets.env` на сервере.

## 8. Сервер

Текущий хост: `203.0.113.10` (`hub-host`) — почти свободный VPS.  
AI Hub: **8100** (API), опционально **3100** (Web). Есть nginx `:80` и xray `:443` — не ломать.
