# Эксплуатация

## Day-2

- Обновления: `deploy/scripts/update.sh --instance <id>` после релиза образов  
- Смотрите `GET /health` и логи контейнеров (`api`, `bot`, `web`)  
- Бюджеты: Web Usage + `/usage` в Telegram для owner  
- Бэкапы: регулярно архивируйте `data/`, volumes и `secrets.env`  

## Короткий release checklist

1. CI зелёный на `main`  
2. Миграции применены (Alembic)  
3. Health OK на staging/prod  
4. Bot polling / Web доступны  
5. В артефакте релиза нет секретов  

## Инциденты

- Блокировка хаба: Telegram `/lock` / `/unlock` (owner)  
- Прервать запросы: `/abort <id|all>`  
- Утечка ключей: ротация в `secrets.env` и recreate API/bot  
