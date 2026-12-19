# Свои провайдеры и узлы

Пользователь может подключить OpenAI-compatible endpoint: облако, LAN (`http://192.168.x.x:port`) или свой сервер.

- Записи лежат в `user_providers`. Ключи шифруются Fernet в `secret_blob`.
- В ответах только fingerprint ключа.
- LAN / loopback / HTTP требуют `allow_lan=true` (явное согласие).
- Metadata-адреса облака (`169.254.169.254` и аналоги) запрещены.
- Чат может передать `user_provider_id`, чтобы этот ход шёл на пользовательский endpoint.
- Сопряжённые узлы Local Runtime видны в `GET /api/v1/devices/mine`, их можно отозвать.

Hub-wide ключи оператора в `secrets.env` остаются цепочкой по умолчанию, если пользователь не выбрал свой провайдер.
