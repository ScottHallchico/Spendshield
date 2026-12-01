"""Legitimacy scorer: hybrid rule features + IsolationForest anomaly model."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

import numpy as np
from sklearn.ensemble import IsolationForest

from spendshield_core.schemas import RequestFeature


@dataclass
class ScoreResult:
    score: float
    rule_score: float
    anomaly_score: float
    evidence: list[str] = field(default_factory=list)


class LegitimacyScorer:
    """Computes [0, 1] legitimacy score (1 = clearly legitimate, 0 = likely DoW/abusive)."""

    def __init__(self, use_model: bool = True, random_state: int = 42) -> None:
        self.use_model = use_model
        self._model = IsolationForest(
            n_estimators=50,
            contamination=0.1,
            random_state=random_state,
        )
        self._model_fitted = False
        self._fit_baseline()

    @staticmethod
    def _vectorize(feat: RequestFeature) -> list[float]:
        size_map = {"small": 1.0, "medium": 2.0, "large": 3.0, "xl": 4.0}
        return [
            min(feat.token_age_sec / 3600.0, 48.0),
            min(feat.requests_per_min / 100.0, 20.0),
            feat.unique_endpoints_ratio,
            feat.error_ratio_recent,
            size_map.get(feat.payload_size_bucket, 1.0),
            1.0 if feat.is_authenticated else 0.0,
        ]

    def _fit_baseline(self) -> None:
        # Synthetic benign baseline distribution so the model is ready at cold start
        rng = np.random.default_rng(42)
        n = 200
        baseline = np.column_stack(
            [
                rng.uniform(2.0, 48.0, n),       # mature token age (hours)
                rng.uniform(0.05, 1.2, n),       # normal RPM (5..120)
                rng.uniform(0.3, 1.0, n),        # healthy endpoint diversity
                rng.uniform(0.0, 0.05, n),       # low error ratio
                rng.choice([1.0, 2.0], n),       # small/medium payload
                np.ones(n),                      # authenticated
            ]
        )
        self._model.fit(baseline)
        self._model_fitted = True

    def fit(self, benign_samples: Iterable[RequestFeature]) -> None:
        rows = [self._vectorize(s) for s in benign_samples]
        if len(rows) >= 20:
            self._model.fit(np.array(rows))
            self._model_fitted = True

    @staticmethod
    def _rule_score(feat: RequestFeature) -> tuple[float, list[str]]:
        evidence: list[str] = []
        rule_score = 1.0

        if not feat.is_authenticated:
            rule_score -= 0.45
            evidence.append("unauthenticated_request")

        if feat.token_age_sec < 300:
            rule_score -= 0.18
            evidence.append("fresh_token_lt_5m")

        if feat.requests_per_min >= 400:
            rule_score -= 0.40
            evidence.append("extreme_request_rate")
        elif feat.requests_per_min >= 180:
            rule_score -= 0.22
            evidence.append("burst_request_rate")
        elif feat.requests_per_min >= 90:
            rule_score -= 0.08
            evidence.append("elevated_request_rate")

        if feat.unique_endpoints_ratio < 0.2 and feat.requests_per_min > 80:
            rule_score -= 0.18
            evidence.append("single_endpoint_hammering")

        if feat.payload_size_bucket in ("large", "xl") and feat.requests_per_min > 100:
            rule_score -= 0.15
            evidence.append("heavy_payload_amplification")

        if feat.error_ratio_recent > 0.25:
            rule_score -= 0.15
            evidence.append("high_recent_error_ratio")

        if feat.endpoint == "/api/report" and feat.requests_per_min > 120:
            rule_score -= 0.15
            evidence.append("expensive_endpoint_targeting")

        return max(0.0, min(1.0, rule_score)), evidence

    def _combine(self, rule_score: float, evidence: list[str], raw_df: float | None) -> ScoreResult:
        if raw_df is not None:
            anomaly_score = max(0.0, min(1.0, 0.65 + raw_df * 1.8))
            if anomaly_score < 0.45:
                evidence.append("isolation_forest_outlier")
            combined = 0.65 * rule_score + 0.35 * anomaly_score
        else:
            anomaly_score = rule_score
            combined = rule_score

        final_score = round(max(0.0, min(1.0, combined)), 4)
        return ScoreResult(
            score=final_score,
            rule_score=round(rule_score, 4),
            anomaly_score=round(anomaly_score, 4),
            evidence=evidence,
        )

    def score_batch(self, feats: list[RequestFeature]) -> list[ScoreResult]:
        if not feats:
            return []
        if self.use_model and self._model_fitted:
            mat = np.array([self._vectorize(f) for f in feats])
            dfs = self._model.decision_function(mat)
        else:
            dfs = [None] * len(feats)

        results: list[ScoreResult] = []
        for feat, raw_df in zip(feats, dfs):
            r_score, evidence = self._rule_score(feat)
            results.append(self._combine(r_score, evidence, float(raw_df) if raw_df is not None else None))
        return results

    def score_request(self, feat: RequestFeature) -> ScoreResult:
        return self.score_batch([feat])[0]
