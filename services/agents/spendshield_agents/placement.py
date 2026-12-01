"""Placement agent: shifts cross-cloud traffic weights based on latency, errors, and quota."""

from __future__ import annotations

from spendshield_core.schemas import (
    ActionType,
    CloudName,
    CloudState,
    Intent,
    PredictedImpact,
    RiskLevel,
    RouterConfig,
)


class PlacementAgent:
    """Optimizes AWS/GCP split based on live cloud latency, error rate, and remaining quota."""

    name = "placement"

    def propose(self, cloud_states: dict[CloudName, CloudState], config: RouterConfig) -> list[Intent]:
        aws = cloud_states.get(CloudName.AWS)
        gcp = cloud_states.get(CloudName.GCP)
        if not aws or not gcp:
            return []

        intents: list[Intent] = []

        # Shift 15% away from degraded, high-latency, or near-quota cloud
        if (aws.p95_ms - gcp.p95_ms > 90 or aws.error_rate - gcp.error_rate > 0.05 or aws.quota_used_pct > 80) and config.weights.get("aws", 50) > 20:
            intents.append(
                Intent(
                    agent=self.name,
                    action=ActionType.SHIFT_WEIGHT.value,
                    params={"from": "aws", "to": "gcp", "percent": 15.0},
                    predicted=PredictedImpact(cost_delta_usd=-0.05, p95_ms_delta=-60.0, legit_success_delta=0.03),
                    risk=RiskLevel.LOW,
                    evidence=[f"aws_p95={aws.p95_ms}", f"gcp_p95={gcp.p95_ms}", f"aws_quota={aws.quota_used_pct}%"],
                )
            )
        elif (gcp.p95_ms - aws.p95_ms > 90 or gcp.error_rate - aws.error_rate > 0.05 or gcp.quota_used_pct > 80) and config.weights.get("gcp", 50) > 20:
            intents.append(
                Intent(
                    agent=self.name,
                    action=ActionType.SHIFT_WEIGHT.value,
                    params={"from": "gcp", "to": "aws", "percent": 15.0},
                    predicted=PredictedImpact(cost_delta_usd=0.02, p95_ms_delta=-60.0, legit_success_delta=0.03),
                    risk=RiskLevel.LOW,
                    evidence=[f"gcp_p95={gcp.p95_ms}", f"aws_p95={aws.p95_ms}", f"gcp_quota={gcp.quota_used_pct}%"],
                )
            )

        return intents
