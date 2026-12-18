# AI Task Router, Fallback и Privacy (Этап 7)

В `ai_hub_llm`, расширение ModelRouter (ADR-002). Политики Local Only / Local Preferred / Cloud Preferred / Cloud Only / Per Project / Per Task. Restricted → только локально. Fallback с трассировкой и без циклов. SideEffectGuard не повторяет внешние side effects. CostOptimizer разделяет расчётную и подтверждённую экономию. Evaluation Engine — версионируемые datasets v1/v2.

Канон: [TASK_ROUTER.md](TASK_ROUTER.md).
