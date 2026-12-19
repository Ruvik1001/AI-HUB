# Wait и monitor для задач

Durable jobs остаются на worker или устройстве. API только ждёт или подписывается.

## Wait

`POST /api/v1/tasks/{id}/wait?timeout=30`

Блокирует вызывающего до `completed`, `failed`, `cancelled`, `expired` или `dead_letter`, либо до timeout (макс. 120 с). В ответе есть `wait.timed_out`.

Режим wait — когда следующий шаг нельзя начинать, пока job не закончится.

## Monitor

Создание задачи сразу возвращает `id`. `GET /api/v1/tasks/{id}` — снимок. `GET /api/v1/tasks/{id}/events?timeout=60` — SSE со сменой статуса.

Режим monitor — когда основной поток живёт дальше, а отдельный агент смотрит долгий скрипт, computer-use или скачивание модели.
