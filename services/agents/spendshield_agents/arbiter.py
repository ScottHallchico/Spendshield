"""Arbiter: ranks competing agent intents by multi-objective utility."""

from __future__ import annotations

from spendshield_core.policy import ArbiterWeights
from spendshield_core.schemas import Intent, RiskLevel


class Arbiter:
    """Ranks competing intents: utility = w1*availability - w2*cost - w3*risk."""

    def __init__(self, weights: ArbiterWeights | None = None) -> None:
        self.weights = weights or ArbiterWeights()

    def score_intent(self, intent: Intent) -> float:
        risk_penalty = {
            RiskLevel.LOW: 0.05,
            RiskLevel.MEDIUM: 0.35,
            RiskLevel.HIGH: 0.85,
        }.get(intent.risk, 0.5)

        # Normalize deltas into comparable unit scales
        avail_term = intent.predicted.legit_success_delta * 10.0 - (intent.predicted.p95_ms_delta / 500.0)
        cost_term = intent.predicted.cost_delta_usd  # negative cost_delta is savings -> improves utility

        utility = (
            self.weights.availability * avail_term
            - self.weights.cost * cost_term
            - self.weights.risk * risk_penalty
        )
        return round(utility, 4)

    def rank(self, intents: list[Intent]) -> list[Intent]:
        scored: list[Intent] = []
        for intent in intents:
            copy = intent.model_copy(update={"utility_score": self.score_intent(intent)})
            scored.append(copy)
        scored.sort(key=lambda i: i.utility_score or -999.0, reverse=True)
        return scored
