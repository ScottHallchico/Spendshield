"""Canonical Pydantic schemas for SpendShield data and control planes."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class CloudName(str, Enum):
    AWS = "aws"
    GCP = "gcp"


class RouteTarget(str, Enum):
    AWS = "aws"
    GCP = "gcp"
    QUARANTINE = "quarantine"
    BLOCKED = "blocked"


class ActionType(str, Enum):
    SHIFT_WEIGHT = "shift_weight"
    THROTTLE_TENANT = "throttle_tenant"
    SET_QUARANTINE_THRESHOLD = "set_quarantine_threshold"
    DEGRADE_ENDPOINT = "degrade_endpoint"
    CAP_CONCURRENCY = "cap_concurrency"
    RESTORE_DEFAULTS = "restore_defaults"
    QUARANTINE_COHORT = "quarantine_cohort"
    # Deliberately unsafe/unsupported actions used in faulty-agent tests
    DISABLE_CONTROL = "disable_control"
    UNBOUNDED_SCALE = "unbounded_scale"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class CommitStage(str, Enum):
    PENDING = "pending"
    CANARY = "canary"
    PROMOTED = "promoted"
    ROLLED_BACK = "rolled_back"
    REJECTED = "rejected"


class RequestFeature(BaseModel):
    """Feature-only representation of an incoming request (never stores raw payloads)."""

    request_id: str = Field(default_factory=lambda: str(uuid4()))
    ts: datetime = Field(default_factory=utc_now)
    tenant: str
    endpoint: str
    token_age_sec: float = Field(ge=0.0)
    payload_size_bucket: str = Field(pattern="^(small|medium|large|xl)$")
    rate_bucket: str = Field(pattern="^(low|normal|elevated|burst|extreme)$")
    requests_per_min: float = Field(ge=0.0)
    unique_endpoints_ratio: float = Field(ge=0.0, le=1.0, default=0.5)
    error_ratio_recent: float = Field(ge=0.0, le=1.0, default=0.0)
    is_authenticated: bool = True
    residency_tag: str = "global"
    score: float = Field(ge=0.0, le=1.0, default=1.0)
    route: RouteTarget = RouteTarget.AWS
    latency_ms: float = Field(ge=0.0, default=0.0)
    status_code: int = 200
    cold_start: bool = False
    estimated_cost_usd: float = Field(ge=0.0, default=0.0)
    # Server-side provenance fields (identity_hash set by edge-gateway; first_seen_age_sec overwritten by ledger)
    identity_hash: str | None = None
    first_seen_age_sec: float | None = Field(default=None, ge=0.0)
    # Optional ground-truth label for load-lab oracle evaluation only (stripped before any decision)
    label: str | None = None


class CohortRule(BaseModel):
    """Cohort-scoped mitigation rule applied by router and simulator."""

    tenant: str = "*"
    endpoint: str | None = None
    cohort: Literal["trusted", "untrusted", "all"] = "untrusted"
    mode: Literal["throttle", "quarantine", "block"] = "quarantine"
    max_rpm: int | None = Field(default=None, ge=1)


class RobustBounds(BaseModel):
    """PARR provenance-anchored harm bounds logged with each replay decision."""

    n_T: int = Field(ge=0)
    k_T: int = Field(ge=0)
    n_U: int = Field(ge=0)
    k_U: int = Field(ge=0)
    m_bar: float = Field(ge=0.0)
    trusted_bound: float = Field(ge=0.0)
    untrusted_bound: float = Field(ge=0.0)
    delta_T: float = Field(ge=0.0)
    delta_U: float = Field(ge=0.0)
    trusted_ok: bool
    untrusted_ok: bool
    sufficient_trusted_evidence: bool = True
    downgraded: bool = False
    original_params: dict[str, Any] | None = None


class TelemetryBatch(BaseModel):
    """Batch of request features sent from edge/router/workers to telemetry-collector."""

    source: str
    events: list[RequestFeature] = Field(default_factory=list)


class CloudState(BaseModel):
    """Live operational and quota telemetry for a single cloud provider."""

    ts: datetime = Field(default_factory=utc_now)
    cloud: CloudName
    p95_ms: float = Field(ge=0.0, default=45.0)
    error_rate: float = Field(ge=0.0, le=1.0, default=0.005)
    cold_start_rate: float = Field(ge=0.0, le=1.0, default=0.02)
    quota_used_pct: float = Field(ge=0.0, le=100.0, default=5.0)
    active_concurrency: int = Field(ge=0, default=0)
    max_concurrency: int = Field(ge=1, default=100)
    healthy: bool = True
    supported_residency: list[str] = Field(default_factory=lambda: ["global", "us", "eu", "in"])


class BudgetState(BaseModel):
    """Budget and quota accounting per cloud (and optionally per tenant)."""

    scope_id: str  # e.g., "cloud:aws", "cloud:gcp", "tenant:tenant-a"
    cloud: CloudName | None = None
    period: str = "daily"
    spend_usd: float = Field(ge=0.0, default=0.0)
    daily_limit_usd: float = Field(gt=0.0, default=2.0)
    burn_rate_usd_per_hour: float = Field(ge=0.0, default=0.0)
    quota_used_pct: float = Field(ge=0.0, le=100.0, default=0.0)
    projected_daily_spend_usd: float = Field(ge=0.0, default=0.0)
    forecast_exhaustion_minutes: float | None = None


class PredictedImpact(BaseModel):
    cost_delta_usd: float = 0.0
    p95_ms_delta: float = 0.0
    legit_success_delta: float = 0.0


class Intent(BaseModel):
    """Structured action proposal emitted by an autonomous agent (never direct API calls)."""

    intent_id: str = Field(default_factory=lambda: str(uuid4()))
    ts: datetime = Field(default_factory=utc_now)
    agent: str
    action: str
    params: dict[str, Any] = Field(default_factory=dict)
    predicted: PredictedImpact = Field(default_factory=PredictedImpact)
    risk: RiskLevel = RiskLevel.LOW
    evidence: list[str] = Field(default_factory=list)
    ttl_seconds: int = Field(gt=0, default=120)
    utility_score: float | None = None


class GateResult(BaseModel):
    """Output of the deterministic invariant gate."""

    intent_id: str
    passed: bool
    violated_invariants: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    checked_at: datetime = Field(default_factory=utc_now)


class ReplayMetrics(BaseModel):
    """Aggregate predicted or observed metrics from simulation or canary execution."""

    total_cost_usd: float = Field(ge=0.0)
    p95_latency_ms: float = Field(ge=0.0)
    legit_success_rate: float = Field(ge=0.0, le=1.0)
    attack_cost_usd: float = Field(ge=0.0)
    quota_peak_pct: dict[str, float] = Field(default_factory=dict)
    trusted_success_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    untrusted_success_rate: float | None = Field(default=None, ge=0.0, le=1.0)


class ReplayResult(BaseModel):
    """Comparison of status quo vs proposed intent over recent recorded request features."""

    intent_id: str
    passed: bool
    sample_size: int = Field(ge=0)
    baseline: ReplayMetrics
    proposed: ReplayMetrics
    cost_delta_usd: float
    p95_delta_ms: float
    legit_success_delta: float
    reasons: list[str] = Field(default_factory=list)
    gate_mode: str = "legacy"
    robust: RobustBounds | None = None
    final_params: dict[str, Any] | None = None
    simulated_at: datetime = Field(default_factory=utc_now)


class RouterConfig(BaseModel):
    """Live routing and admission policy read by the edge-gateway and router."""

    policy_version: int = 1
    weights: dict[str, float] = Field(default_factory=lambda: {"aws": 50.0, "gcp": 50.0})
    quarantine_threshold: float = Field(ge=0.0, le=1.0, default=0.45)
    hard_block_threshold: float = Field(ge=0.0, le=1.0, default=0.15)
    quarantine_max_concurrency: int = Field(ge=1, default=5)
    tenant_rate_limits_rpm: dict[str, int] = Field(default_factory=dict)
    degraded_endpoints: list[str] = Field(default_factory=list)
    cloud_concurrency_caps: dict[str, int] = Field(default_factory=lambda: {"aws": 100, "gcp": 100})
    cohort_rules: list[CohortRule] = Field(default_factory=list)
    per_identity_rpm_cap: int | None = Field(default=None, ge=1)
    canary_pct: float = Field(ge=0.0, le=100.0, default=0.0)
    canary_weights: dict[str, float] | None = None
    updated_at: datetime = Field(default_factory=utc_now)


class DecisionRecord(BaseModel):
    """Tamper-evident signed record of every safety-pipeline decision."""

    sequence: int
    record_id: str = Field(default_factory=lambda: str(uuid4()))
    ts: datetime = Field(default_factory=utc_now)
    intent: Intent
    gate_result: GateResult
    replay_result: ReplayResult | None = None
    commit_stage: CommitStage
    outcome: str
    prev_hash: str
    record_hash: str
    signature: str
    signer_key_id: str = "local-kms-dev-key"
    witness_anchor_id: str | None = None
