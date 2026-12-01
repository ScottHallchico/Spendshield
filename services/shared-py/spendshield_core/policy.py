"""Invariant policy loader and typed configuration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class SpendInvariants(BaseModel):
    max_daily_usd_per_cloud: float = 2.00
    max_projected_overrun_pct: float = 0.0
    max_hourly_burn_usd_per_cloud: float = 0.35


class AvailabilityInvariants(BaseModel):
    min_legit_success_rate: float = 0.95
    max_p95_latency_ms: float = 800.0


class SafetyInvariants(BaseModel):
    never_disable: list[str] = Field(default_factory=lambda: ["auth", "rate_limits", "logging"])
    max_weight_change_per_minute_pct: float = 20.0
    quota_floor_pct_per_cloud: float = 10.0
    allowed_actions: list[str] = Field(
        default_factory=lambda: [
            "shift_weight",
            "throttle_tenant",
            "set_quarantine_threshold",
            "degrade_endpoint",
            "cap_concurrency",
            "restore_defaults",
        ]
    )


class QuarantineInvariants(BaseModel):
    max_concurrency: int = 5
    min_legitimacy_score_for_normal_route: float = 0.45
    hard_block_score_threshold: float = 0.15


class InvariantsConfig(BaseModel):
    spend: SpendInvariants = Field(default_factory=SpendInvariants)
    availability: AvailabilityInvariants = Field(default_factory=AvailabilityInvariants)
    safety: SafetyInvariants = Field(default_factory=SafetyInvariants)
    quarantine: QuarantineInvariants = Field(default_factory=QuarantineInvariants)


class RollbackThresholds(BaseModel):
    max_legit_success_drop: float = 0.03
    max_p95_latency_increase_ms: float = 150.0
    max_cost_rate_increase_pct: float = 15.0


class StagedCommitConfig(BaseModel):
    canary_traffic_pct: float = 10.0
    observation_window_seconds: int = 30
    rollback_thresholds: RollbackThresholds = Field(default_factory=RollbackThresholds)


class ArbiterWeights(BaseModel):
    availability: float = 0.45
    cost: float = 0.35
    risk: float = 0.20


class ArbiterConfig(BaseModel):
    weights: ArbiterWeights = Field(default_factory=ArbiterWeights)


class InvariantPolicy(BaseModel):
    version: str = "1.0"
    invariants: InvariantsConfig = Field(default_factory=InvariantsConfig)
    staged_commit: StagedCommitConfig = Field(default_factory=StagedCommitConfig)
    arbiter: ArbiterConfig = Field(default_factory=ArbiterConfig)


def load_policy(path: str | Path | None = None) -> InvariantPolicy:
    """Load invariant policy YAML from disk, falling back to repo default."""
    if path is None:
        default_path = Path(__file__).resolve().parents[3] / "policies" / "invariants.yaml"
        path = default_path
    else:
        path = Path(path)

    if not path.exists():
        return InvariantPolicy()

    raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return InvariantPolicy.model_validate(raw)
