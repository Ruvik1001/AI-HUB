# Preflight сервера

**Русский** | [English](SERVER_PREFLIGHT.md)

Выполнять до любых изменений сервера. Записывать только yes/no и версии. Не снимать dump таблиц и не печатать секреты.

```bash
./deploy/scripts/preflight.sh --instance myhub --target server --dry-run
```

Собрать:

1. Hostname, ОС, архитектура, роль (sanitized)
2. SSH-связность без эха пароля
3. Диск / RAM / CPU
4. Версии Docker Engine и Compose
5. Доступность 80/443 и SSH
6. Текущий inventory Compose-проекта
7. Текущий `DEPLOYMENT_VERSION` и digest образов
8. Связность БД (`pg_isready`) без dump таблиц
9. Наличие backup и последнее evidence restore-drill
10. Наличие ключей секретов (`set` / `placeholder` / `absent`)
11. Доступность образов по digest
12. Матрица совместимости и версии контракта

Остановиться, если найдена неизвестная production БД, нет backup или есть риск потери данных. Не запускать `docker compose down -v`.
