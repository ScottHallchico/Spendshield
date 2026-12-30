"""Staged Commit & Automatic Rollback Controller."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from spendshield_core.policy import InvariantPolicy, load_policy
from spendshield_core.schemas import CommitStage, Intent, ReplayMetrics, RouterConfig
from replay_simulator import apply_intent_to_config


@dataclass
class CommitOutcome:
    stage: CommitStage
    active_config: RouterConfig
    reason: str


class CommitController:
    """Applies approved intents via canary slice -> live health check -> promote or auto-rollback."""

    def __init__(self, policy: InvariantPolicy | None = None) -> None:
        self.policy = policy or load_policy()
        self._rollback_snapshot: RouterConfig | None = None
        self._pending_config: RouterConfig | None = None
        self._baseline_metrics: ReplayMetrics | None = None
        self._pending_intent: Intent | None = None
        self._staged_at: datetime | None = None

    @property
    def pending_intent(self) -> Intent | None:
        return self._pending_intent

    @property
    def pending_config(self) -> RouterConfig | None:
        return self._pending_config

    @property
    def rollback_snapshot(self) -> RouterConfig | None:
        return self._rollback_snapshot

    @property
    def staged_at(self) -> datetime | None:
        return self._staged_at

    def has_pending(self) -> bool:
        return self._pending_config is not None

    def stage_canary(
        self,
        intent: Intent,
        current_config: RouterConfig,
        baseline_metrics: ReplayMetrics,
        *,
        staged_at: datetime | None = None,
    ) -> CommitOutcome:
        """Step 1: Apply proposed config on a small canary slice (e.g., 10% of traffic)."""
        self._rollback_snapshot = current_config.model_copy(deep=True)
        candidate = apply_intent_to_config(current_config, intent)
        self._pending_config = candidate
        self._baseline_metrics = baseline_metrics
        self._pending_intent = intent
        self._staged_at = staged_at or datetime.now(timezone.utc)

        canary_cfg = current_config.model_copy(deep=True)
        canary_cfg.canary_pct = self.policy.staged_commit.canary_traffic_pct
        canary_cfg.canary_weights = dict(candidate.weights)
        canary_cfg.quarantine_threshold = candidate.quarantine_threshold
        canary_cfg.tenant_rate_limits_rpm = dict(candidate.tenant_rate_limits_rpm)
        canary_cfg.degraded_endpoints = list(candidate.degraded_endpoints)
        canary_cfg.cohort_rules = [r.model_copy(deep=True) for r in candidate.cohort_rules]
        canary_cfg.policy_version += 1

        return CommitOutcome(
            stage=CommitStage.CANARY,
            active_config=canary_cfg,
            reason=f"Staged on {canary_cfg.canary_pct}% canary slice",
        )

    def evaluate_and_finalize(
        self,
        observed_canary: ReplayMetrics,
        *,
        control_baseline: ReplayMetrics | None = None,
    ) -> CommitOutcome:
        """Step 2: Compare live canary metrics against rollback thresholds; promote or roll back."""
        if self._rollback_snapshot is None or self._pending_config is None or self._baseline_metrics is None:
            raise RuntimeError("No active canary deployment to finalize")

        thr = self.policy.staged_commit.rollback_thresholds
        base = control_baseline or self._baseline_metrics

        # Prefer trusted-cohort success drop when both baseline and observed provide it
        if base.trusted_success_rate is not None and observed_canary.trusted_success_rate is not None:
            success_drop = base.trusted_success_rate - observed_canary.trusted_success_rate
            drop_label = "trusted_success_drop"
        else:
            success_drop = base.legit_success_rate - observed_canary.legit_success_rate
            drop_label = "legit_success_drop"

        latency_increase = observed_canary.p95_latency_ms - base.p95_latency_ms
        cost_increase_pct = (
            ((observed_canary.total_cost_usd - base.total_cost_usd) / max(1e-6, base.total_cost_usd)) * 100.0
        )

        rollback_reasons: list[str] = []
        if success_drop > thr.max_legit_success_drop:
            rollback_reasons.append(f"{drop_label}={success_drop:.3f}>{thr.max_legit_success_drop}")
        if latency_increase > thr.max_p95_latency_increase_ms:
            rollback_reasons.append(f"p95_increase={latency_increase:.1f}ms>{thr.max_p95_latency_increase_ms}")
        if cost_increase_pct > thr.max_cost_rate_increase_pct:
            rollback_reasons.append(f"cost_increase={cost_increase_pct:.1f}%>{thr.max_cost_rate_increase_pct}%")

        if rollback_reasons:
            restored = self._rollback_snapshot.model_copy(deep=True)
            restored.canary_pct = 0.0
            restored.canary_weights = None
            restored.policy_version += 1
            self._clear()
            return CommitOutcome(
                stage=CommitStage.ROLLED_BACK,
                active_config=restored,
                reason="Auto-rollback triggered: " + ", ".join(rollback_reasons),
            )

        promoted = self._pending_config.model_copy(deep=True)
        promoted.canary_pct = 0.0
        promoted.canary_weights = None
        self._clear()
        return CommitOutcome(
            stage=CommitStage.PROMOTED,
            active_config=promoted,
            reason="Canary healthy; promoted to 100%",
        )

    def _clear(self) -> None:
        self._rollback_snapshot = None
        self._pending_config = None
        self._baseline_metrics = None
        self._pending_intent = None
        self._staged_at = None
