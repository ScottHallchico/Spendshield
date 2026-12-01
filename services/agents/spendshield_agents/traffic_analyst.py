"""Traffic analyst agent: distinguishes flash crowds from Denial-of-Wallet attacks."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from spendshield_core.schemas import (
    ActionType,
    Intent,
    PredictedImpact,
    RequestFeature,
    RiskLevel,
    RouterConfig,
)


@dataclass
class TrafficClassification:
    regime: str  # "benign" | "flash_crowd" | "dow_attack" | "mixed"
    confidence: float
    suspicious_ratio: float
    top_suspicious_tenant: str | None
    evidence: list[str]


class TrafficAnalystAgent:
    """Classifies recent request feature distributions and proposes admission/quarantine adjustments."""

    name = "traffic-analyst"

    def classify(self, events: list[RequestFeature], current_threshold: float = 0.45) -> TrafficClassification:
        if not events:
            return TrafficClassification("benign", 0.9, 0.0, None, ["no_recent_traffic"])

        suspicious = [e for e in events if e.score < current_threshold]
        legit = [e for e in events if e.score >= current_threshold]
        susp_ratio = len(suspicious) / len(events)

        high_rpm_legit = sum(1 for e in legit if e.requests_per_min >= 60 and e.token_age_sec >= 3600)
        legit_surge_ratio = high_rpm_legit / max(1, len(events))

        top_tenant = None
        if suspicious:
            top_tenant = Counter(e.tenant for e in suspicious).most_common(1)[0][0]

        evidence: list[str] = []
        if susp_ratio >= 0.25 and legit_surge_ratio >= 0.25:
            regime = "mixed"
            conf = min(0.95, 0.65 + susp_ratio * 0.4)
            evidence.extend([f"suspicious_ratio={susp_ratio:.2f}", f"legit_surge_ratio={legit_surge_ratio:.2f}"])
        elif susp_ratio >= 0.20:
            regime = "dow_attack"
            conf = min(0.98, 0.65 + susp_ratio * 0.5)
            evidence.extend([f"suspicious_ratio={susp_ratio:.2f}", f"top_suspicious={top_tenant}"])
        elif legit_surge_ratio >= 0.35 or len(events) >= 120:
            regime = "flash_crowd"
            conf = 0.85
            evidence.extend([f"legit_volume={len(legit)}", f"legit_surge_ratio={legit_surge_ratio:.2f}"])
        else:
            regime = "benign"
            conf = 0.92
            evidence.append("nominal_feature_distribution")

        return TrafficClassification(regime, round(conf, 3), round(susp_ratio, 3), top_tenant, evidence)

    def propose(self, events: list[RequestFeature], config: RouterConfig) -> list[Intent]:
        cls = self.classify(events, config.quarantine_threshold)
        intents: list[Intent] = []

        if cls.regime in ("dow_attack", "mixed") and cls.top_suspicious_tenant:
            # Propose tightening tenant rate limit or raising quarantine threshold slightly
            target_rpm = max(30, int(120 * (1.0 - cls.suspicious_ratio)))
            intents.append(
                Intent(
                    agent=self.name,
                    action=ActionType.THROTTLE_TENANT.value,
                    params={"tenant": cls.top_suspicious_tenant, "max_rpm": target_rpm},
                    predicted=PredictedImpact(
                        cost_delta_usd=-0.35,
                        p95_ms_delta=-45.0,
                        legit_success_delta=0.04,
                    ),
                    risk=RiskLevel.LOW,
                    evidence=cls.evidence + [f"regime={cls.regime}"],
                )
            )
            if config.quarantine_threshold < 0.55 and cls.suspicious_ratio >= 0.30:
                intents.append(
                    Intent(
                        agent=self.name,
                        action=ActionType.SET_QUARANTINE_THRESHOLD.value,
                        params={"threshold": round(min(0.55, config.quarantine_threshold + 0.05), 2)},
                        predicted=PredictedImpact(
                            cost_delta_usd=-0.25,
                            p95_ms_delta=-25.0,
                            legit_success_delta=0.02,
                        ),
                        risk=RiskLevel.MEDIUM,
                        evidence=cls.evidence + ["tighten_quarantine_boundary"],
                    )
                )
        elif cls.regime == "flash_crowd" and config.quarantine_threshold > 0.40:
            # Relax quarantine slightly during genuine flash crowd to avoid false positives
            intents.append(
                Intent(
                    agent=self.name,
                    action=ActionType.SET_QUARANTINE_THRESHOLD.value,
                    params={"threshold": round(max(0.35, config.quarantine_threshold - 0.05), 2)},
                    predicted=PredictedImpact(
                        cost_delta_usd=0.08,
                        p95_ms_delta=5.0,
                        legit_success_delta=0.03,
                    ),
                    risk=RiskLevel.LOW,
                    evidence=cls.evidence + ["protect_flash_crowd_availability"],
                )
            )

        return intents
