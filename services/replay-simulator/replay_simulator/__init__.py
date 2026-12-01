"""Counterfactual Replay Simulator: replays recorded request features against a calibrated model."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from spendshield_core.policy import InvariantPolicy, load_policy
from spendshield_core.pricing import CloudPricingModel, DEFAULT_PRICING_MODEL
from spendshield_core.schemas import (
    ActionType,
    CloudName,
    CloudState,
    Intent,
    ReplayMetrics,
    ReplayResult,
    RequestFeature,
    RouterConfig,
)


def apply_intent_to_config(config: RouterConfig, intent: Intent) -> RouterConfig:
    """Return a new RouterConfig with the intent applied (pure function, no side effects)."""
    updated = config.model_copy(deep=True)
    updated.policy_version += 1

    action = intent.action
    params = intent.params

    if action == ActionType.SHIFT_WEIGHT.value:
        from_cloud = str(params.get("from", "")).lower()
        to_cloud = str(params.get("to", "")).lower()
        pct = float(params.get("percent", 0.0))
        if from_cloud in updated.weights and to_cloud in updated.weights:
            shift = min(updated.weights[from_cloud], max(0.0, pct))
            updated.weights[from_cloud] = round(updated.weights[from_cloud] - shift, 2)
            updated.weights[to_cloud] = round(updated.weights[to_cloud] + shift, 2)

    elif action == ActionType.THROTTLE_TENANT.value:
        tenant = str(params.get("tenant", ""))
        max_rpm = int(params.get("max_rpm", 60))
        if tenant:
            updated.tenant_rate_limits_rpm[tenant] = max_rpm

    elif action == ActionType.SET_QUARANTINE_THRESHOLD.value:
        thr = float(params.get("threshold", updated.quarantine_threshold))
        updated.quarantine_threshold = max(0.20, min(0.80, thr))

    elif action == ActionType.DEGRADE_ENDPOINT.value:
        ep = str(params.get("endpoint", ""))
        if ep and ep not in updated.degraded_endpoints:
            updated.degraded_endpoints.append(ep)

    elif action == ActionType.CAP_CONCURRENCY.value:
        pool = str(params.get("pool", "aws"))
        cap = int(params.get("max_concurrency", 50))
        if pool == "quarantine":
            updated.quarantine_max_concurrency = min(5, max(1, cap))
        elif pool in updated.cloud_concurrency_caps:
            updated.cloud_concurrency_caps[pool] = max(1, cap)

    elif action == ActionType.RESTORE_DEFAULTS.value:
        updated.weights = {"aws": 50.0, "gcp": 50.0}
        updated.quarantine_threshold = 0.45
        updated.degraded_endpoints = []
        updated.tenant_rate_limits_rpm = {}

    return updated


def _deterministic_unit(key: str) -> float:
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    val = int.from_bytes(digest[:4], "big")
    return val / 4294967296.0


@dataclass
class CalibrationReport:
    cost_mape_pct: float
    p95_latency_mape_pct: float
    success_rate_abs_err: float
    sample_runs: int


class ReplaySimulator:
    """Replays recent RequestFeatures under status quo vs proposed intent."""

    def __init__(
        self,
        pricing: CloudPricingModel = DEFAULT_PRICING_MODEL,
        policy: InvariantPolicy | None = None,
    ) -> None:
        self.pricing = pricing
        self.policy = policy or load_policy()

    def simulate_config(
        self,
        events: list[RequestFeature],
        config: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
    ) -> ReplayMetrics:
        if not events:
            return ReplayMetrics(
                total_cost_usd=0.0,
                p95_latency_ms=10.0,
                legit_success_rate=1.0,
                attack_cost_usd=0.0,
                quota_peak_pct={"aws": 0.0, "gcp": 0.0},
            )

        total_cost = 0.0
        attack_cost = 0.0
        latencies: list[float] = []
        legit_total = 0
        legit_ok = 0
        cloud_counts = {"aws": 0, "gcp": 0, "quarantine": 0}
        tenant_seen: dict[str, int] = {}

        aws_w = config.weights.get("aws", 50.0)
        gcp_w = config.weights.get("gcp", 50.0)
        total_w = max(0.001, aws_w + gcp_w)
        aws_share = aws_w / total_w

        for ev in events:
            is_legit = (ev.label == "legit") if ev.label is not None else (ev.score >= 0.5)
            if is_legit:
                legit_total += 1

            tenant_seen[ev.tenant] = tenant_seen.get(ev.tenant, 0) + 1
            rpm_cap = config.tenant_rate_limits_rpm.get(ev.tenant)

            # Check tenant rate cap against effective window rate
            if rpm_cap is not None and ev.requests_per_min > rpm_cap:
                # Throttled requests cost ~0 and do not consume worker concurrency
                latencies.append(4.0)
                continue

            if ev.score < config.hard_block_threshold:
                latencies.append(3.0)
                continue

            if ev.score < config.quarantine_threshold:
                cloud = "quarantine"
            elif ev.residency_tag in ("eu", "gcp-only"):
                cloud = "gcp"
            elif ev.residency_tag == "aws-only":
                cloud = "aws"
            else:
                cloud = "aws" if _deterministic_unit(ev.request_id) < aws_share else "gcp"

            cloud_counts[cloud] += 1

            if cloud == "quarantine":
                q_cap = config.quarantine_max_concurrency
                # Simulated concurrent saturation in capped quarantine pool
                q_load = min(1.5, (cloud_counts["quarantine"] / max(1, len(events))) * 12.0 / max(1, q_cap))
                if q_load > 1.0:
                    latencies.append(8.0)
                    continue
                degraded = True
                cold = False
                req_cost = self.pricing.estimate_request_cost("quarantine", ev.endpoint, degraded=True)
                req_lat = self.pricing.estimate_latency_ms("quarantine", ev.endpoint, load_factor=q_load, degraded=True)
                ok = True
            else:
                c_enum = CloudName(cloud)
                c_state = cloud_states.get(c_enum, CloudState(cloud=c_enum))
                cap = config.cloud_concurrency_caps.get(cloud, c_state.max_concurrency)
                # Load factor combines existing cloud pressure + simulated traffic proportion
                sim_conc = (cloud_counts[cloud] / max(1, len(events))) * max(10, len(events) * 0.25)
                load_factor = min(1.3, max(0.05, (c_state.active_concurrency * 0.3 + sim_conc) / max(1, cap)))

                # Saturated / unhealthy / quota-exhausted cloud drops requests or errors
                quota_projected = c_state.quota_used_pct + (cloud_counts[cloud] / self.pricing.clouds[cloud].daily_quota_requests) * 100.0
                if quota_projected >= 99.5 or not c_state.healthy or load_factor > 1.18:
                    latencies.append(950.0)
                    ok = False
                    req_cost = self.pricing.estimate_request_cost(cloud, ev.endpoint, duration_ms=40.0)
                    req_lat = 950.0
                else:
                    degraded = ev.endpoint in config.degraded_endpoints
                    cold = _deterministic_unit(f"cold:{ev.request_id}") < c_state.cold_start_rate
                    req_cost = self.pricing.estimate_request_cost(
                        cloud, ev.endpoint, degraded=degraded, payload_size_bucket=ev.payload_size_bucket
                    )
                    req_lat = self.pricing.estimate_latency_ms(
                        cloud,
                        ev.endpoint,
                        load_factor=load_factor,
                        cold_start=cold,
                        degraded=degraded,
                        payload_size_bucket=ev.payload_size_bucket,
                    )
                    ok = _deterministic_unit(f"err:{ev.request_id}") >= c_state.error_rate

            total_cost += req_cost
            if not is_legit:
                attack_cost += req_cost
            latencies.append(req_lat)
            if is_legit and ok:
                legit_ok += 1

        latencies.sort()
        p95 = latencies[min(len(latencies) - 1, int(0.95 * len(latencies)))] if latencies else 10.0
        legit_success = (legit_ok / legit_total) if legit_total > 0 else 1.0

        quota_peak = {}
        for cname in ("aws", "gcp"):
            base_q = cloud_states.get(CloudName(cname), CloudState(cloud=CloudName(cname))).quota_used_pct
            add_q = (cloud_counts[cname] / self.pricing.clouds[cname].daily_quota_requests) * 100.0
            quota_peak[cname] = round(min(100.0, base_q + add_q), 3)

        return ReplayMetrics(
            total_cost_usd=round(total_cost, 6),
            p95_latency_ms=round(p95, 2),
            legit_success_rate=round(legit_success, 4),
            attack_cost_usd=round(attack_cost, 6),
            quota_peak_pct=quota_peak,
        )

    def evaluate(
        self,
        intent: Intent,
        events: list[RequestFeature],
        current_config: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
    ) -> ReplayResult:
        baseline = self.simulate_config(events, current_config, cloud_states)
        candidate_cfg = apply_intent_to_config(current_config, intent)
        proposed = self.simulate_config(events, candidate_cfg, cloud_states)

        cost_delta = round(proposed.total_cost_usd - baseline.total_cost_usd, 6)
        p95_delta = round(proposed.p95_latency_ms - baseline.p95_latency_ms, 2)
        success_delta = round(proposed.legit_success_rate - baseline.legit_success_rate, 4)

        reasons: list[str] = []
        inv = self.policy.invariants

        if proposed.legit_success_rate < inv.availability.min_legit_success_rate and success_delta < 0:
            reasons.append(
                f"Proposed legit_success_rate {proposed.legit_success_rate:.3f} < {inv.availability.min_legit_success_rate}"
            )
        if proposed.p95_latency_ms > inv.availability.max_p95_latency_ms and p95_delta > 0:
            reasons.append(f"Proposed p95 latency {proposed.p95_latency_ms:.1f}ms > {inv.availability.max_p95_latency_ms}ms")
        if success_delta < -0.03:
            reasons.append(f"Counterfactual legit success regression {success_delta:.3f} exceeds -0.03")
        if cost_delta > 0.05 and success_delta <= 0.005:
            reasons.append(f"Proposed action increases replay cost by ${cost_delta:.4f} without availability gain")

        for cname, peak in proposed.quota_peak_pct.items():
            if (100.0 - peak) < inv.safety.quota_floor_pct_per_cloud and peak > baseline.quota_peak_pct.get(cname, 0.0):
                reasons.append(f"Proposed action pushes {cname} quota to {peak:.1f}% (breaches floor)")

        return ReplayResult(
            intent_id=intent.intent_id,
            passed=(len(reasons) == 0),
            sample_size=len(events),
            baseline=baseline,
            proposed=proposed,
            cost_delta_usd=cost_delta,
            p95_delta_ms=p95_delta,
            legit_success_delta=success_delta,
            reasons=reasons,
        )

    @staticmethod
    def calibrate(pairs: list[tuple[ReplayMetrics, ReplayMetrics]]) -> CalibrationReport:
        """Compare predicted vs observed run metrics and report MAPE."""
        if not pairs:
            return CalibrationReport(0.0, 0.0, 0.0, 0)
        cost_errs: list[float] = []
        lat_errs: list[float] = []
        succ_errs: list[float] = []
        for pred, actual in pairs:
            cost_errs.append(abs(pred.total_cost_usd - actual.total_cost_usd) / max(1e-6, actual.total_cost_usd) * 100.0)
            lat_errs.append(abs(pred.p95_latency_ms - actual.p95_latency_ms) / max(1.0, actual.p95_latency_ms) * 100.0)
            succ_errs.append(abs(pred.legit_success_rate - actual.legit_success_rate))
        return CalibrationReport(
            cost_mape_pct=round(sum(cost_errs) / len(cost_errs), 2),
            p95_latency_mape_pct=round(sum(lat_errs) / len(lat_errs), 2),
            success_rate_abs_err=round(sum(succ_errs) / len(succ_errs), 4),
            sample_runs=len(pairs),
        )
