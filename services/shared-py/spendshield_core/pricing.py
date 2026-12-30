"""Calibrated serverless pricing, latency, and quota formulas for AWS Lambda & GCP Cloud Run."""

from __future__ import annotations

from dataclasses import dataclass, field
import random


@dataclass(frozen=True)
class EndpointProfile:
    """Execution profile for a sample protected endpoint."""

    base_duration_ms: float
    memory_mb: int
    cold_start_penalty_ms: float
    degraded_duration_ms: float


@dataclass(frozen=True)
class CloudCostParams:
    """Published serverless unit-cost parameters (USD)."""

    per_request_usd: float
    per_gb_sec_usd: float
    base_cold_start_prob: float
    concurrency_limit: int
    daily_quota_requests: int


DEFAULT_ENDPOINTS: dict[str, EndpointProfile] = {
    "/health": EndpointProfile(
        base_duration_ms=8.0,
        memory_mb=128,
        cold_start_penalty_ms=80.0,
        degraded_duration_ms=5.0,
    ),
    "/api/compute": EndpointProfile(
        base_duration_ms=110.0,
        memory_mb=512,
        cold_start_penalty_ms=260.0,
        degraded_duration_ms=25.0,
    ),
    "/api/report": EndpointProfile(
        base_duration_ms=240.0,
        memory_mb=1024,
        cold_start_penalty_ms=340.0,
        degraded_duration_ms=35.0,
    ),
}

DEFAULT_CLOUD_PARAMS: dict[str, CloudCostParams] = {
    "aws": CloudCostParams(
        per_request_usd=0.0000012,  # API Gateway + Lambda per-request
        per_gb_sec_usd=0.0000166667,
        base_cold_start_prob=0.04,
        concurrency_limit=100,
        daily_quota_requests=50_000,
    ),
    "gcp": CloudCostParams(
        per_request_usd=0.0000004,  # Cloud Run per-request
        per_gb_sec_usd=0.00002400,
        base_cold_start_prob=0.03,
        concurrency_limit=100,
        daily_quota_requests=50_000,
    ),
    "quarantine": CloudCostParams(
        per_request_usd=0.0000001,  # Cached/degraded capped Cloud Run
        per_gb_sec_usd=0.00000500,
        base_cold_start_prob=0.005,
        concurrency_limit=5,
        daily_quota_requests=10_000,
    ),
}


@dataclass
class CloudPricingModel:
    """Estimates cost, execution latency, and quota consumption per request."""

    endpoints: dict[str, EndpointProfile] = field(default_factory=lambda: dict(DEFAULT_ENDPOINTS))
    clouds: dict[str, CloudCostParams] = field(default_factory=lambda: dict(DEFAULT_CLOUD_PARAMS))
    # Calibration multiplier tuned against small live runs
    cost_calibration_factor: float = 1.0
    latency_calibration_factor: float = 1.0

    def get_endpoint(self, endpoint: str) -> EndpointProfile:
        return self.endpoints.get(
            endpoint,
            EndpointProfile(
                base_duration_ms=60.0,
                memory_mb=256,
                cold_start_penalty_ms=180.0,
                degraded_duration_ms=15.0,
            ),
        )

    def estimate_request_cost(
        self,
        cloud: str,
        endpoint: str,
        duration_ms: float | None = None,
        degraded: bool = False,
        payload_size_bucket: str = "small",
    ) -> float:
        """Compute estimated USD cost for a single request."""
        if cloud == "blocked":
            return 0.0
        params = self.clouds.get(cloud, self.clouds["aws"])
        ep = self.get_endpoint(endpoint)

        if cloud == "quarantine" or degraded:
            exec_ms = ep.degraded_duration_ms
            mem_gb = 0.128
        else:
            size_mult = {"small": 1.0, "medium": 1.2, "large": 1.6, "xl": 2.2}.get(payload_size_bucket, 1.0)
            exec_ms = duration_ms if duration_ms is not None else ep.base_duration_ms * size_mult
            mem_gb = ep.memory_mb / 1024.0

        gb_seconds = mem_gb * (max(exec_ms, 1.0) / 1000.0)
        raw_cost = params.per_request_usd + gb_seconds * params.per_gb_sec_usd
        return raw_cost * self.cost_calibration_factor

    def estimate_latency_ms(
        self,
        cloud: str,
        endpoint: str,
        load_factor: float = 0.1,
        cold_start: bool = False,
        degraded: bool = False,
        payload_size_bucket: str = "small",
    ) -> float:
        """Estimate request latency in ms under current load factor (active / cap)."""
        if cloud == "blocked":
            return 3.0
        ep = self.get_endpoint(endpoint)
        if cloud == "quarantine" or degraded:
            base = ep.degraded_duration_ms
            queue_penalty = max(0.0, load_factor - 0.6) * 180.0
            return (base + queue_penalty) * self.latency_calibration_factor

        size_mult = {"small": 1.0, "medium": 1.15, "large": 1.45, "xl": 1.9}.get(payload_size_bucket, 1.0)
        base = ep.base_duration_ms * size_mult
        # Nonlinear queueing penalty as concurrency approaches limit
        queue_penalty = 0.0
        if load_factor > 0.7:
            queue_penalty = ((load_factor - 0.7) / 0.3) ** 2 * 220.0
        cold = ep.cold_start_penalty_ms if cold_start else 0.0
        return (base + queue_penalty + cold) * self.latency_calibration_factor

    def perturbed(self, rng: random.Random) -> CloudPricingModel:
        """Return a perturbed pricing model for independent canary/world execution."""
        return CloudPricingModel(
            endpoints=dict(self.endpoints),
            clouds=dict(self.clouds),
            cost_calibration_factor=round(self.cost_calibration_factor * rng.uniform(0.90, 1.15), 4),
            latency_calibration_factor=round(self.latency_calibration_factor * rng.uniform(0.85, 1.25), 4),
        )


DEFAULT_PRICING_MODEL = CloudPricingModel()
