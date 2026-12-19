# Свои провайдеры и узлы

Пользователь может подключить OpenAI-compatible endpoint: облако, LAN (`http://192.168.x.x:port`) или свой сервер.

- Записи лежат в `user_providers`. Ключи шифруются Fernet в `secret_blob`.
- В ответах только fingerprint ключа.
- LAN / loopback / HTTP требуют `allow_lan=true` (явное согласие).
- Metadata-адреса облака (`169.254.169.254` и аналоги) запрещены.
- Чат может передать `user_provider_id`, чтобы этот ход шёл на пользовательский endpoint.
- Чат может передать `local_device_id`, чтобы owner-ход ушёл на сопряжённый узел Local Runtime. Участие узла в серверных задачах остаётся отдельным opt-in.
- Сопряжённые узлы Local Runtime видны в `GET /api/v1/devices/mine`, их можно отозвать.
- Чат IDE также может выбрать `local` и обратиться к loopback Runtime напрямую; inference остаётся в Runtime.

Hub-wide ключи оператора в `secrets.env` остаются цепочкой по умолчанию, если пользователь не выбрал свой провайдер.
