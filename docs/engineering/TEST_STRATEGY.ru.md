# Стратегия тестирования

Канон: [TEST_STRATEGY.md](TEST_STRATEGY.md). Skip ≠ Pass.

Отдельный CI-шаг (промпт 03c): `AIHUB_SKIP_ARQ=0` + `tests/test_arq_enqueue_live.py` — полный skip считается FAIL.
