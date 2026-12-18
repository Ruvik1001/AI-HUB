# Готовность к production (честно)

См. [PRODUCTION_HARDENING_REPORT.ru.md](PRODUCTION_HARDENING_REPORT.ru.md) для актуального статуса на основе доказательств.

| Заявление | Допустимо когда |
|-------|----------------|
| Limited beta / internal pilot | Suite зелёный; dedicated DB или fail-closed RLS + `aihub_app`; операторы принимают gates NOT RUN |
| Single-tenant production | + restore drill измерен на цели; staging digests; signing/backup keys offline |
| Multi-tenant production | + shared-DB RLS доказан с `aihub_app`; pool leak tests; load/chaos |

Не используйте «enterprise-grade» / «fully secure» без доказательств.