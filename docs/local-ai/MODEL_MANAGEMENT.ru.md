# Model Management (RU)

Каноническая версия: [MODEL_MANAGEMENT.md](MODEL_MANAGEMENT.md).

Документ описывает реализованное поведение Local AI Platform (этапы 1–11). Не объявляйте платформу поддерживаемой без зелёных сборок/тестов для целевого runner.

Загрузка и chat принимают catalog id вида `catalog/fixture-tiny`. Runtime сопоставляет их с adapter ref (`fixture-tiny`) или путём установленного GGUF. IDE Local AI Manager вызывает тот же `/load`; чат с моделью `local` по-прежнему загружает модель по запросу.
