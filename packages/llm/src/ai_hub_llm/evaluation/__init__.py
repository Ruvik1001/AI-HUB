"""Model Evaluation Engine — versioned datasets and aggregate scores."""

from ai_hub_llm.evaluation.engine import (
    EvalRunRecord,
    ModelEvaluationEngine,
    ModelScorecard,
    aggregate_category_scores,
)

__all__ = [
    "EvalRunRecord",
    "ModelEvaluationEngine",
    "ModelScorecard",
    "aggregate_category_scores",
]
