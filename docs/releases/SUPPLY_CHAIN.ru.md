# Цепочка поставок ПО (Platform)

Канон: [SUPPLY_CHAIN.md](SUPPLY_CHAIN.md).

- Версия: файл `VERSION` (единственный SoT продукта); `pyproject` = PEP 440-карта (`0.2.0-pilot` → `0.2.0a0`)
- Каналы: `pilot` / `rc` / `stable` (stable пока не заявлен) — см. [CHANNELS.md](CHANNELS.md)
- Публикация запрещена при падении P0-гейтов или skip обязательных job
- Cosign: **UNVERIFIED**, пока нет настроенного OIDC/KMS — не заявлять «signed»
