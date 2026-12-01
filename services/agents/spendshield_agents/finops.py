"""FinOps agent: monitors spend/quota burn and proposes cost-containment intents."""

from __future__ import annotations

from spendshield_core.schemas import (
    ActionType,
    BudgetState,
    CloudName,
    Intent,
    PredictedImpact,
    RiskLevel,
    RouterConfig,
)


class FinOpsAgent:
    """Forecasts daily budget exhaustion and proposes throttling, degradation, or cheaper-cloud shifts."""

    name = "finops"

    def propose(
        self,
        budgets: dict[CloudName, BudgetState],
        tenant_spend: dict[str, float],
        config: RouterConfig,
    ) -> list[Intent]:
        intents: list[Intent] = []
        aws_b = budgets.get(CloudName.AWS)
        gcp_b = budgets.get(CloudName.GCP)
        if not aws_b or not gcp_b:
            return intents

        # If one cloud is burning significantly faster or near quota/budget, shift 15% away
        aws_pressure = max(aws_b.quota_used_pct / 100.0, aws_b.spend_usd / aws_b.daily_limit_usd)
        gcp_pressure = max(gcp_b.quota_used_pct / 100.0, gcp_b.spend_usd / gcp_b.daily_limit_usd)

        if aws_pressure - gcp_pressure >= 0.15 and config.weights.get("aws", 50.0) > 20.0:
            intents.append(
                Intent(
                    agent=self.name,
                    action=ActionType.SHIFT_WEIGHT.value,
                    params={"from": "aws", "to": "gcp", "percent": 15.0},
                    predicted=PredictedImpact(cost_delta_usd=-0.28, p95_ms_delta=-10.0, legit_success_delta=0.01),
                    risk=RiskLevel.LOW,
                    evidence=[f"aws_pressure={aws_pressure:.2f}", f"gcp_pressure={gcp_pressure:.2f}"],
                )
            )
        elif gcp_pressure - aws_pressure >= 0.15 and config.weights.get("gcp", 50.0) > 20.0:
            intents.append(
                Intent(
                    agent=self.name,
                    action=ActionType.SHIFT_WEIGHT.value,
                    params={"from": "gcp", "to": "aws", "percent": 15.0},
                    predicted=PredictedImpact(cost_delta_usd=-0.22, p95_ms_delta=-10.0, legit_success_delta=0.01),
                    risk=RiskLevel.LOW,
                    evidence=[f"gcp_pressure={gcp_pressure:.2f}", f"aws_pressure={aws_pressure:.2f}"],
                )
            )

        # If burn rate threatens daily budget, degrade expensive /api/report endpoint and throttle top spender
        high_burn = any(
            (b.forecast_exhaustion_minutes is not None and b.forecast_exhaustion_minutes < 180.0)
            or b.burn_rate_usd_per_hour > 0.25
            for b in (aws_b, gcp_b)
        )
        if high_burn:
            if "/api/report" not in config.degraded_endpoints:
                intents.append(
                    Intent(
                        agent=self.name,
                        action=ActionType.DEGRADE_ENDPOINT.value,
                        params={"endpoint": "/api/report", "mode": "cached_summary"},
                        predicted=PredictedImpact(cost_delta_usd=-0.45, p95_ms_delta=-80.0, legit_success_delta=0.0),
                        risk=RiskLevel.MEDIUM,
                        evidence=["high_burn_rate_forecast", "degrade_heavy_report_endpoint"],
                    )
                )
            if tenant_spend:
                top_tenant, top_cost = max(tenant_spend.items(), key=lambda kv: kv[1])
                if top_cost > 0.01:
                    intents.append(
                        Intent(
                            agent=self.name,
                            action=ActionType.THROTTLE_TENANT.value,
                            params={"tenant": top_tenant, "max_rpm": 60},
                            predicted=PredictedImpact(cost_delta_usd=-0.30, p95_ms_delta=-20.0, legit_success_delta=0.0),
                            risk=RiskLevel.LOW,
                            evidence=[f"top_spender={top_tenant}", f"spend_usd={top_cost:.4f}"],
                        )
                    )

        return intents
