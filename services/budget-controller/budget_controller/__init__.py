"""Budget controller: per-cloud and per-tenant spend accounting and burn-rate forecast."""

from __future__ import annotations

from collections import defaultdict

from spendshield_core.pricing import CloudPricingModel, DEFAULT_PRICING_MODEL
from spendshield_core.schemas import BudgetState, CloudName, RequestFeature, RouteTarget


class BudgetController:
    """Tracks real-time USD spend and service quota burn across clouds and tenants."""

    def __init__(
        self,
        daily_limit_usd_per_cloud: float = 2.00,
        pricing: CloudPricingModel = DEFAULT_PRICING_MODEL,
    ) -> None:
        self.daily_limit_usd_per_cloud = daily_limit_usd_per_cloud
        self.pricing = pricing
        self._cloud_spend: dict[CloudName, float] = {CloudName.AWS: 0.0, CloudName.GCP: 0.0}
        self._cloud_requests: dict[CloudName, int] = {CloudName.AWS: 0, CloudName.GCP: 0}
        self._tenant_spend: dict[str, float] = defaultdict(float)
        self._recent_window_spend: dict[CloudName, float] = {CloudName.AWS: 0.0, CloudName.GCP: 0.0}

    def record_events(self, events: list[RequestFeature], window_seconds: float = 10.0) -> None:
        self._recent_window_spend = {CloudName.AWS: 0.0, CloudName.GCP: 0.0}
        for ev in events:
            cost = ev.estimated_cost_usd
            if cost <= 0.0 and ev.route != RouteTarget.BLOCKED:
                cost = self.pricing.estimate_request_cost(
                    cloud=ev.route.value,
                    endpoint=ev.endpoint,
                    duration_ms=ev.latency_ms if ev.latency_ms > 0 else None,
                    degraded=(ev.route == RouteTarget.QUARANTINE),
                    payload_size_bucket=ev.payload_size_bucket,
                )
            self._tenant_spend[ev.tenant] += cost
            if ev.route == RouteTarget.AWS:
                self._cloud_spend[CloudName.AWS] += cost
                self._cloud_requests[CloudName.AWS] += 1
                self._recent_window_spend[CloudName.AWS] += cost
            elif ev.route == RouteTarget.GCP:
                self._cloud_spend[CloudName.GCP] += cost
                self._cloud_requests[CloudName.GCP] += 1
                self._recent_window_spend[CloudName.GCP] += cost

        self._last_window_seconds = max(1.0, window_seconds)

    def get_cloud_budgets(self) -> dict[CloudName, BudgetState]:
        budgets: dict[CloudName, BudgetState] = {}
        window_sec = getattr(self, "_last_window_seconds", 10.0)
        for cloud in (CloudName.AWS, CloudName.GCP):
            spend = self._cloud_spend[cloud]
            burn_hr = (self._recent_window_spend[cloud] / window_sec) * 3600.0
            remaining = max(0.0, self.daily_limit_usd_per_cloud - spend)
            exhaustion_min = (remaining / burn_hr) * 60.0 if burn_hr > 1e-9 else None
            daily_quota = self.pricing.clouds[cloud.value].daily_quota_requests
            quota_pct = min(100.0, (self._cloud_requests[cloud] / daily_quota) * 100.0)

            budgets[cloud] = BudgetState(
                scope_id=f"cloud:{cloud.value}",
                cloud=cloud,
                spend_usd=round(spend, 6),
                daily_limit_usd=self.daily_limit_usd_per_cloud,
                burn_rate_usd_per_hour=round(burn_hr, 4),
                quota_used_pct=round(quota_pct, 3),
                projected_daily_spend_usd=round(spend + burn_hr * 12.0, 4),
                forecast_exhaustion_minutes=round(exhaustion_min, 1) if exhaustion_min is not None else None,
            )
        return budgets

    def get_tenant_spend(self) -> dict[str, float]:
        return {k: round(v, 6) for k, v in self._tenant_spend.items()}
