"""Counterfactual Replay Simulator: replays recorded request features against a parametric model."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Iterable

from spendshield_core.cohorts import match_cohort_rule, resolve_identity_hash
from spendshield_core.policy import InvariantPolicy, load_policy
from spendshield_core.pricing import CloudPricingModel, DEFAULT_PRICING_MODEL
from spendshield_core.schemas import (
    ActionType,
    CloudName,
    CloudState,
    CohortRule,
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
        cohort_split = bool(params.get("cohort_split", False))
        if tenant:
            if cohort_split:
                # Downgraded PARR throttle: apply RPM cap to trusted cohort, quarantine untrusted cohort
                updated.cohort_rules = [
                    r for r in updated.cohort_rules if not (r.tenant == tenant and r.endpoint is None)
                ]
                updated.cohort_rules.append(
                    CohortRule(tenant=tenant, cohort="trusted", mode="throttle", max_rpm=max_rpm)
                )
                updated.cohort_rules.append(
                    CohortRule(tenant=tenant, cohort="untrusted", mode="quarantine")
                )
            else:
                updated.tenant_rate_limits_rpm[tenant] = max_rpm

    elif action == ActionType.QUARANTINE_COHORT.value:
        tenant = str(params.get("tenant", "*"))
        endpoint = params.get("endpoint")
        cohort = str(params.get("cohort", "untrusted"))
        if cohort in ("trusted", "untrusted", "all"):
            new_rule = CohortRule(
                tenant=tenant,
                endpoint=str(endpoint) if endpoint is not None else None,
                cohort=cohort,  # type: ignore[arg-type]
                mode="quarantine",
            )
            if not any(
                r.tenant == new_rule.tenant
                and r.endpoint == new_rule.endpoint
                and r.cohort == new_rule.cohort
                and r.mode == new_rule.mode
                for r in updated.cohort_rules
            ):
                updated.cohort_rules.append(new_rule)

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
        updated.cohort_rules = []
        updated.per_identity_rpm_cap = None

    return updated


def _deterministic_unit(key: str) -> float:
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    val = int.from_bytes(digest[:4], "big")
    return val / 4294967296.0


@dataclass(frozen=True)
class RequestOutcome:
    """Per-request execution outcome produced by ReplaySimulator.execute()."""

    request_id: str
    route: str
    served: bool
    ok: bool
    degraded: bool
    cost_usd: float
    latency_ms: float
    status_code: int = 200


@dataclass
class CalibrationReport:
    cost_mape_pct: float
    p95_latency_mape_pct: float
    success_rate_abs_err: float
    sample_runs: int


def _score_legit_proxy(ev: RequestFeature) -> bool:
    """Label-free legitimacy proxy used by the legacy replay gate."""
    return ev.score >= 0.5


QUARANTINE_BUCKET_SEC: float = 10.0
# Calibrated to ~60 req per 10s bucket (12.0 / 60.0): q_cap=5 saturates at 25 req/10s (2.5 req/s).
QUARANTINE_LOAD_PER_REQ: float = 0.20


def quarantine_bucket_id(ts: datetime, bucket_sec: float = QUARANTINE_BUCKET_SEC) -> int:
    """Return fixed wall-clock bucket index shared by replay, re-check, canary, and live execution."""
    return int(ts.timestamp() // bucket_sec)


def compute_quarantine_load(
    bucket_q_count: int,
    quarantine_max_concurrency: int,
    *,
    rate_scale: float = 1.0,
) -> float:
    """Rate-based quarantine load factor for a single 10s bucket.

    Depends only on the bucket's quarantine request count (scaled by ``rate_scale`` for
    sampled canary slices), never on quarantine's share of total traffic or window length.
    """
    return min(
        1.5,
        (bucket_q_count * max(1.0, float(rate_scale)) * QUARANTINE_LOAD_PER_REQ)
        / max(1, quarantine_max_concurrency),
    )


def _event_identity_key(ev: RequestFeature) -> str:
    return resolve_identity_hash(ev)


class ReplaySimulator:
    """Replays recent RequestFeatures under status quo vs proposed intent."""

    def __init__(
        self,
        pricing: CloudPricingModel = DEFAULT_PRICING_MODEL,
        policy: InvariantPolicy | None = None,
        salt: str = "",
    ) -> None:
        self.pricing = pricing
        self.policy = policy or load_policy()
        self.salt = salt

    def _unit(self, key: str) -> float:
        return _deterministic_unit(f"{self.salt}:{key}" if self.salt else key)

    def execute(
        self,
        events: list[RequestFeature],
        config: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
        *,
        trusted: set[str] | None = None,
        window_sec: float = 10.0,
        rate_scale: float = 1.0,
    ) -> list[RequestOutcome]:
        """Execute every request in ``events`` under ``config`` without inspecting any ground-truth tags."""
        if not events:
            return []

        outcomes: list[RequestOutcome | None] = [None] * len(events)
        cloud_counts = {"aws": 0, "gcp": 0, "quarantine": 0}
        bucket_q_counts: dict[int, int] = {}
        win_scale = 10.0 / max(1.0, float(window_sec))

        aws_w = config.weights.get("aws", 50.0)
        gcp_w = config.weights.get("gcp", 50.0)
        total_w = max(0.001, aws_w + gcp_w)
        aws_share = aws_w / total_w

        # Process chronologically (tie-broken by request_id) so per-bucket admission is
        # identical across live ticks, multi-tick replay, and arbitrary list concatenations,
        # while preserving original input order in the returned outcomes list.
        order = sorted(range(len(events)), key=lambda i: (events[i].ts, events[i].request_id))

        for idx in order:
            ev = events[idx]
            id_key = _event_identity_key(ev)
            is_trusted = (id_key in trusted) if trusted is not None else False

            # 1. Per-identity static rate cap (static_rate_limit baseline)
            if config.per_identity_rpm_cap is not None and ev.requests_per_min > config.per_identity_rpm_cap:
                outcomes[idx] = RequestOutcome(
                    request_id=ev.request_id,
                    route="blocked",
                    served=False,
                    ok=False,
                    degraded=False,
                    cost_usd=0.0,
                    latency_ms=4.0,
                    status_code=429,
                )
                continue

            # 2. Cohort-scoped rules (applied before global score thresholds)
            rule = match_cohort_rule(ev, is_trusted, config.cohort_rules) if config.cohort_rules else None
            forced_quarantine = False
            if rule is not None:
                if rule.mode == "block":
                    outcomes[idx] = RequestOutcome(
                        request_id=ev.request_id,
                        route="blocked",
                        served=False,
                        ok=False,
                        degraded=False,
                        cost_usd=0.0,
                        latency_ms=3.0,
                        status_code=403,
                    )
                    continue
                if rule.mode == "throttle":
                    cap = rule.max_rpm if rule.max_rpm is not None else 60
                    if ev.requests_per_min > cap:
                        outcomes[idx] = RequestOutcome(
                            request_id=ev.request_id,
                            route="blocked",
                            served=False,
                            ok=False,
                            degraded=False,
                            cost_usd=0.0,
                            latency_ms=4.0,
                            status_code=429,
                        )
                        continue
                elif rule.mode == "quarantine":
                    forced_quarantine = True

            # 3. Tenant-wide RPM rate limit (skipped if an explicit cohort rule handled this request)
            if rule is None:
                rpm_cap = config.tenant_rate_limits_rpm.get(ev.tenant)
                if rpm_cap is not None and ev.requests_per_min > rpm_cap:
                    outcomes[idx] = RequestOutcome(
                        request_id=ev.request_id,
                        route="blocked",
                        served=False,
                        ok=False,
                        degraded=False,
                        cost_usd=0.0,
                        latency_ms=4.0,
                        status_code=429,
                    )
                    continue

            # 4. Score-based admission & routing
            if not forced_quarantine and ev.score < config.hard_block_threshold:
                outcomes[idx] = RequestOutcome(
                    request_id=ev.request_id,
                    route="blocked",
                    served=False,
                    ok=False,
                    degraded=False,
                    cost_usd=0.0,
                    latency_ms=3.0,
                    status_code=403,
                )
                continue

            if forced_quarantine or ev.score < config.quarantine_threshold:
                cloud = "quarantine"
            elif ev.residency_tag in ("eu", "gcp-only"):
                cloud = "gcp"
            elif ev.residency_tag == "aws-only":
                cloud = "aws"
            else:
                cloud = "aws" if self._unit(ev.request_id) < aws_share else "gcp"

            cloud_counts[cloud] += 1

            if cloud == "quarantine":
                bid = quarantine_bucket_id(ev.ts)
                bucket_q_counts[bid] = bucket_q_counts.get(bid, 0) + 1
                q_load = compute_quarantine_load(
                    bucket_q_counts[bid],
                    config.quarantine_max_concurrency,
                    rate_scale=rate_scale,
                )
                if q_load > 1.0:
                    outcomes[idx] = RequestOutcome(
                        request_id=ev.request_id,
                        route="quarantine",
                        served=False,
                        ok=False,
                        degraded=True,
                        cost_usd=0.0,
                        latency_ms=8.0,
                        status_code=429,
                    )
                    continue
                req_cost = self.pricing.estimate_request_cost("quarantine", ev.endpoint, degraded=True)
                req_lat = self.pricing.estimate_latency_ms(
                    "quarantine", ev.endpoint, load_factor=q_load, degraded=True
                )
                outcomes[idx] = RequestOutcome(
                    request_id=ev.request_id,
                    route="quarantine",
                    served=True,
                    ok=True,
                    degraded=True,
                    cost_usd=req_cost,
                    latency_ms=req_lat,
                    status_code=200,
                )
            else:
                c_enum = CloudName(cloud)
                c_state = cloud_states.get(c_enum, CloudState(cloud=c_enum))
                cap = config.cloud_concurrency_caps.get(cloud, c_state.max_concurrency)
                sim_conc = (cloud_counts[cloud] / max(1, len(events))) * max(10.0, len(events) * 0.25) * win_scale
                load_factor = min(1.3, max(0.05, (c_state.active_concurrency * 0.3 + sim_conc) / max(1, cap)))

                quota_projected = (
                    c_state.quota_used_pct
                    + (cloud_counts[cloud] / self.pricing.clouds[cloud].daily_quota_requests) * 100.0
                )
                if quota_projected >= 99.5 or not c_state.healthy or load_factor > 1.18:
                    req_cost = self.pricing.estimate_request_cost(cloud, ev.endpoint, duration_ms=40.0)
                    outcomes[idx] = RequestOutcome(
                        request_id=ev.request_id,
                        route=cloud,
                        served=False,
                        ok=False,
                        degraded=False,
                        cost_usd=req_cost,
                        latency_ms=950.0,
                        status_code=503,
                    )
                else:
                    degraded = ev.endpoint in config.degraded_endpoints
                    cold = self._unit(f"cold:{ev.request_id}") < c_state.cold_start_rate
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
                    ok = self._unit(f"err:{ev.request_id}") >= c_state.error_rate
                    outcomes[idx] = RequestOutcome(
                        request_id=ev.request_id,
                        route=cloud,
                        served=ok,
                        ok=ok,
                        degraded=degraded,
                        cost_usd=req_cost,
                        latency_ms=req_lat,
                        status_code=200 if ok else 500,
                    )

        return [o for o in outcomes if o is not None]

    def aggregate(
        self,
        outcomes: list[RequestOutcome],
        events: list[RequestFeature],
        cloud_states: dict[CloudName, CloudState],
        *,
        legit_fn: Callable[[RequestFeature], bool] | None = None,
        trusted: set[str] | None = None,
    ) -> ReplayMetrics:
        """Aggregate per-request outcomes into ReplayMetrics using ``legit_fn`` (never ground-truth tags)."""
        if not events or not outcomes:
            return ReplayMetrics(
                total_cost_usd=0.0,
                p95_latency_ms=10.0,
                legit_success_rate=1.0,
                attack_cost_usd=0.0,
                quota_peak_pct={"aws": 0.0, "gcp": 0.0},
                trusted_success_rate=1.0 if trusted is not None else None,
                untrusted_success_rate=1.0 if trusted is not None else None,
            )

        is_legit_fn = legit_fn or _score_legit_proxy
        total_cost = 0.0
        attack_cost = 0.0
        latencies: list[float] = []
        legit_total = 0
        legit_ok = 0
        t_total = 0
        t_ok = 0
        u_total = 0
        u_ok = 0
        cloud_counts = {"aws": 0, "gcp": 0}

        for ev, out in zip(events, outcomes):
            total_cost += out.cost_usd
            latencies.append(out.latency_ms)
            if out.route in cloud_counts:
                cloud_counts[out.route] += 1

            is_legit = bool(is_legit_fn(ev))
            if is_legit:
                legit_total += 1
                if out.ok:
                    legit_ok += 1
            else:
                attack_cost += out.cost_usd

            if trusted is not None:
                if _event_identity_key(ev) in trusted:
                    t_total += 1
                    if out.ok:
                        t_ok += 1
                else:
                    u_total += 1
                    if out.ok:
                        u_ok += 1

        latencies.sort()
        p95 = latencies[min(len(latencies) - 1, int(0.95 * len(latencies)))] if latencies else 10.0
        legit_success = (legit_ok / legit_total) if legit_total > 0 else 1.0

        quota_peak = {}
        for cname in ("aws", "gcp"):
            base_q = cloud_states.get(CloudName(cname), CloudState(cloud=CloudName(cname))).quota_used_pct
            add_q = (cloud_counts[cname] / self.pricing.clouds[cname].daily_quota_requests) * 100.0
            quota_peak[cname] = round(min(100.0, base_q + add_q), 3)

        trusted_sr = round(t_ok / t_total, 4) if (trusted is not None and t_total > 0) else (1.0 if trusted is not None else None)
        untrusted_sr = round(u_ok / u_total, 4) if (trusted is not None and u_total > 0) else (1.0 if trusted is not None else None)

        return ReplayMetrics(
            total_cost_usd=round(total_cost, 6),
            p95_latency_ms=round(p95, 2),
            legit_success_rate=round(legit_success, 4),
            attack_cost_usd=round(attack_cost, 6),
            quota_peak_pct=quota_peak,
            trusted_success_rate=trusted_sr,
            untrusted_success_rate=untrusted_sr,
        )

    def simulate_config(
        self,
        events: list[RequestFeature],
        config: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
        *,
        legit_fn: Callable[[RequestFeature], bool] | None = None,
        trusted: set[str] | None = None,
        window_sec: float = 10.0,
        rate_scale: float = 1.0,
    ) -> ReplayMetrics:
        outcomes = self.execute(
            events,
            config,
            cloud_states,
            trusted=trusted,
            window_sec=window_sec,
            rate_scale=rate_scale,
        )
        return self.aggregate(outcomes, events, cloud_states, legit_fn=legit_fn, trusted=trusted)

    def evaluate(
        self,
        intent: Intent,
        events: list[RequestFeature],
        current_config: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
        *,
        legit_fn: Callable[[RequestFeature], bool] | None = None,
        trusted: set[str] | None = None,
        window_sec: float = 10.0,
        gate_mode: str = "legacy",
    ) -> ReplayResult:
        baseline = self.simulate_config(
            events, current_config, cloud_states, legit_fn=legit_fn, trusted=trusted, window_sec=window_sec
        )
        candidate_cfg = apply_intent_to_config(current_config, intent)
        proposed = self.simulate_config(
            events, candidate_cfg, cloud_states, legit_fn=legit_fn, trusted=trusted, window_sec=window_sec
        )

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
            reasons.append(
                f"Proposed p95 latency {proposed.p95_latency_ms:.1f}ms > {inv.availability.max_p95_latency_ms}ms"
            )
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
            gate_mode=gate_mode,
        )

    @staticmethod
    def calibrate(pairs: Iterable[tuple[ReplayMetrics, ReplayMetrics]]) -> CalibrationReport:
        """Compare predicted vs measured real-cloud run metrics and report MAPE."""
        pair_list = list(pairs)
        if not pair_list:
            return CalibrationReport(0.0, 0.0, 0.0, 0)
        cost_errs: list[float] = []
        lat_errs: list[float] = []
        succ_errs: list[float] = []
        for pred, actual in pair_list:
            cost_errs.append(abs(pred.total_cost_usd - actual.total_cost_usd) / max(1e-6, actual.total_cost_usd) * 100.0)
            lat_errs.append(abs(pred.p95_latency_ms - actual.p95_latency_ms) / max(1.0, actual.p95_latency_ms) * 100.0)
            succ_errs.append(abs(pred.legit_success_rate - actual.legit_success_rate))
        return CalibrationReport(
            cost_mape_pct=round(sum(cost_errs) / len(cost_errs), 2),
            p95_latency_mape_pct=round(sum(lat_errs) / len(lat_errs), 2),
            success_rate_abs_err=round(sum(succ_errs) / len(succ_errs), 4),
            sample_runs=len(pair_list),
        )
