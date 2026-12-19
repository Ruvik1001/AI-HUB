# Устранение неполадок

**Русский** | [English](TROUBLESHOOTING.md)

| Симптом | Проверка | Действие |
|---------|----------|----------|
| `/livez` недоступен | `docker compose ps`, логи API | Рестарт API только после чтения логов. Тома не удалять |
| `/readyz` 503, нет worker | `ps` worker, ключ heartbeat Redis | Убедиться, что worker стартовал. Production `/readyz` закрыт, пока нет heartbeat |
| `/readyz` 503, Redis down | health Redis | Вернуть Redis; не ставить `AIHUB_READYZ_SOFT_WORKER` кроме documented break-glass |
| Install зависает на readiness | worker depends_on API started, не healthy | Использовать текущий prod Compose. Старые файлы ждали API healthy и давали deadlock |
| Migrate failed | логи migrate, alembic head | Исправлять вперёд; не делать `DROP DATABASE` |
| Login 401 | seed user, несовпадение JWT | Пересоздавать только disposable instance |
| API startup RLS error на `users` | `hub.yaml` `hub_id` и `HUB_ID` | Сделать одинаковыми; seed ставит RLS из `HUB_ID` |
| Image pull 401 | вход GHCR / digest | Pin digest; не откатываться на неквалифицированные tag Docker Hub |
| Сборка API падает на `av` | версия PyAV в `uv.lock` | Держать pin с wheels (`14.2.0`). Source-only `14.4.0` требует FFmpeg 7 |
| Диск заполнен | `df -h`, размер томов | Расширить диск; чистить неиспользуемые images, не named volumes |
| Restore отказан | `CONFIRM` / имя проекта | Disposable project; production restore требует явный allow flag |

Собрать sanitized bundle: `./deploy/scripts/diagnostic_bundle.sh --instance myhub`.
