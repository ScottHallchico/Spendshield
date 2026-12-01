"""Cloud state monitor: aggregates live latency, errors, cold starts, and quota burn per cloud."""

from __future__ import annotations

from spendshield_core.pricing import CloudPricingModel, DEFAULT_PRICING_MODEL
from spendshield_core.schemas import CloudName, CloudState, RequestFeature, RouteTarget


class CloudStateMonitor:
    """Computes per-cloud operational health and quota utilization from recent telemetry."""

    def __init__(self, pricing: CloudPricingModel = DEFAULT_PRICING_MODEL) -> None:
        self.pricing = pricing
        self._states: dict[CloudName, CloudState] = {
            CloudName.AWS: CloudState(cloud=CloudName.AWS),
            CloudName.GCP: CloudState(cloud=CloudName.GCP),
        }
        self._cumulative_requests: dict[CloudName, int] = {
            CloudName.AWS: 0,
            CloudName.GCP: 0,
        }

    def update_from_events(self, events: list[RequestFeature]) -> dict[CloudName, CloudState]:
        for cloud in (CloudName.AWS, CloudName.GCP):
            target = RouteTarget.AWS if cloud == CloudName.AWS else RouteTarget.GCP
            cloud_events = [e for e in events if e.route == target]
            if not cloud_events:
                continue

            self._cumulative_requests[cloud] += len(cloud_events)
            latencies = sorted(e.latency_ms for e in cloud_events if e.latency_ms > 0)
            if latencies:
                idx = min(len(latencies) - 1, int(0.95 * len(latencies)))
                p95 = latencies[idx]
            else:
                p95 = self._states[cloud].p95_ms

            errors = sum(1 for e in cloud_events if e.status_code >= 500)
            colds = sum(1 for e in cloud_events if e.cold_start)
            daily_quota = self.pricing.clouds[cloud.value].daily_quota_requests
            quota_pct = min(100.0, (self._cumulative_requests[cloud] / daily_quota) * 100.0)
            max_conc = self.pricing.clouds[cloud.value].concurrency_limit
            est_active = min(max_conc, max(1, len(cloud_events) // 3))

            self._states[cloud] = CloudState(
                cloud=cloud,
                p95_ms=round(p95, 2),
                error_rate=round(errors / len(cloud_events), 4),
                cold_start_rate=round(colds / len(cloud_events), 4),
                quota_used_pct=round(quota_pct, 3),
                active_concurrency=est_active,
                max_concurrency=max_conc,
                healthy=(errors / len(cloud_events) < 0.20 and p95 < 1500.0),
            )
        return dict(self._states)

    def set_state(self, state: CloudState) -> None:
        self._states[state.cloud] = state

    def get_states(self) -> dict[CloudName, CloudState]:
        return dict(self._states)
