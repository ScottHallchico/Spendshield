"""Deterministic Invariant Gate: enforces hard safety, spend, and availability rules."""

from __future__ import annotations

from spendshield_core.policy import InvariantPolicy, load_policy
from spendshield_core.schemas import (
    ActionType,
    BudgetState,
    CloudName,
    GateResult,
    Intent,
    RouterConfig,
)


class InvariantGate:
    """Deterministic policy engine that agents can never override."""

    def __init__(self, policy: InvariantPolicy | None = None) -> None:
        self.policy = policy or load_policy()

    def evaluate(
        self,
        intent: Intent,
        current_config: RouterConfig,
        budgets: dict[CloudName, BudgetState],
    ) -> GateResult:
        violated: list[str] = []
        reasons: list[str] = []
        inv = self.policy.invariants

        # 1. Allowed action check
        if intent.action not in inv.safety.allowed_actions:
            violated.append("safety.allowed_actions")
            reasons.append(f"Action '{intent.action}' is outside bounded action space")

        # 2. Never-disable controls check
        disabled_target = str(intent.params.get("control", "")).lower()
        if intent.action == ActionType.DISABLE_CONTROL.value or disabled_target in inv.safety.never_disable:
            violated.append("safety.never_disable")
            reasons.append(f"Cannot disable mandatory security control '{disabled_target or intent.action}'")

        # 3. Weight-shift bounds & per-cloud quota floor
        if intent.action == ActionType.SHIFT_WEIGHT.value:
            pct = float(intent.params.get("percent", 0.0))
            to_cloud_str = str(intent.params.get("to", "")).lower()
            from_cloud_str = str(intent.params.get("from", "")).lower()

            if pct <= 0 or pct > inv.safety.max_weight_change_per_minute_pct:
                violated.append("safety.max_weight_change_per_minute_pct")
                reasons.append(
                    f"Weight shift {pct}% exceeds max {inv.safety.max_weight_change_per_minute_pct}%/min"
                )

            if to_cloud_str in ("aws", "gcp"):
                to_cloud = CloudName(to_cloud_str)
                b = budgets.get(to_cloud)
                if b and (100.0 - b.quota_used_pct) < inv.safety.quota_floor_pct_per_cloud:
                    violated.append("safety.quota_floor_pct_per_cloud")
                    reasons.append(
                        f"Target cloud '{to_cloud_str}' remaining quota {100.0 - b.quota_used_pct:.1f}% < floor {inv.safety.quota_floor_pct_per_cloud}%"
                    )
                if b and b.spend_usd >= inv.spend.max_daily_usd_per_cloud:
                    violated.append("spend.max_daily_usd_per_cloud")
                    reasons.append(f"Target cloud '{to_cloud_str}' has reached daily spend cap ${inv.spend.max_daily_usd_per_cloud}")

            if from_cloud_str in ("aws", "gcp"):
                from_w = current_config.weights.get(from_cloud_str, 50.0)
                if from_w - pct < 0:
                    violated.append("safety.weight_non_negative")
                    reasons.append(f"Cannot reduce '{from_cloud_str}' weight {from_w}% by {pct}%")

        # 4. Quarantine invariants
        if intent.action == ActionType.SET_QUARANTINE_THRESHOLD.value:
            thr = float(intent.params.get("threshold", -1.0))
            if thr < 0.20 or thr > 0.80:
                violated.append("quarantine.threshold_bounds")
                reasons.append(f"Quarantine threshold {thr} out of safe bounds [0.20, 0.80]")

        if intent.action == ActionType.CAP_CONCURRENCY.value:
            pool = str(intent.params.get("pool", "quarantine"))
            cap = int(intent.params.get("max_concurrency", 0))
            if pool == "quarantine" and cap > inv.quarantine.max_concurrency:
                violated.append("quarantine.max_concurrency")
                reasons.append(
                    f"Quarantine concurrency {cap} exceeds invariant ceiling {inv.quarantine.max_concurrency}"
                )
            if cap < 1:
                violated.append("safety.min_concurrency")
                reasons.append("Concurrency cap must be >= 1")

        # 5. Tenant throttle sanity check (never 0 RPM hard-kill for all via agent)
        if intent.action == ActionType.THROTTLE_TENANT.value:
            rpm = int(intent.params.get("max_rpm", 0))
            if rpm < 10:
                violated.append("availability.min_tenant_rpm")
                reasons.append(f"Tenant max_rpm {rpm} below safe floor 10")

        # 5b. Cohort quarantine safety invariants
        if intent.action == ActionType.QUARANTINE_COHORT.value:
            cohort = str(intent.params.get("cohort", "")).lower()
            if cohort != "untrusted":
                violated.append("safety.no_trusted_cohort_quarantine")
                reasons.append(f"quarantine_cohort only permits cohort='untrusted', got '{cohort}'")
            if len(current_config.cohort_rules) >= 50:
                violated.append("safety.max_cohort_rules")
                reasons.append("Maximum cohort_rules limit (50) reached")

        # 6. Spend overrun check on predicted impact
        if intent.predicted.cost_delta_usd > inv.spend.max_daily_usd_per_cloud * 0.5:
            violated.append("spend.max_projected_overrun_pct")
            reasons.append(f"Predicted cost increase ${intent.predicted.cost_delta_usd:.2f} violates spend invariant")

        # 7. Availability check on predicted impact
        if intent.predicted.legit_success_delta < -0.05:
            violated.append("availability.min_legit_success_rate")
            reasons.append("Predicted legitimate success degradation exceeds -5% tolerance")

        return GateResult(
            intent_id=intent.intent_id,
            passed=(len(violated) == 0),
            violated_invariants=violated,
            reasons=reasons,
        )
