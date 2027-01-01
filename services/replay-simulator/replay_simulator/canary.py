"""Independent perturbed canary execution environment for non-circular rollback evaluation."""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

from spendshield_core.cohorts import resolve_identity_hash
from spendshield_core.policy import InvariantPolicy, load_policy
from spendshield_core.pricing import CloudPricingModel, DEFAULT_PRICING_MODEL
from spendshield_core.schemas import CloudName, CloudState, ReplayMetrics, RequestFeature, RouterConfig

from . import ReplaySimulator


@dataclass
class CanaryObservation:
    """Detailed observation comparing independent canary and control slices."""

    canary_metrics: ReplayMetrics
    control_metrics: ReplayMetrics
    trusted_success_control: float | None
    trusted_success_canary: float | None
    n_trusted_canary: int
    n_trusted_control: int


def split_canary_slice(
    events: list[RequestFeature],
    canary_pct: float,
    salt: str = "canary-split",
) -> tuple[list[RequestFeature], list[RequestFeature]]:
    """Deterministically partition events into (canary_events, control_events) by request_id hash."""
    share = max(0.0, min(1.0, canary_pct / 100.0))
    canary_ev: list[RequestFeature] = []
    control_ev: list[RequestFeature] = []
    for ev in events:
        digest = hashlib.sha256(f"{salt}:{ev.request_id}".encode("utf-8")).digest()
        u = int.from_bytes(digest[:4], "big") / 4294967296.0
        if u < share:
            canary_ev.append(ev)
        else:
            control_ev.append(ev)
    return canary_ev, control_ev


class CanaryEnvironment:
    """Simulates live canary execution with independent seeds and perturbed cost/latency/error parameters."""

    def __init__(
        self,
        seed: int = 0,
        base_pricing: CloudPricingModel = DEFAULT_PRICING_MODEL,
        policy: InvariantPolicy | None = None,
    ) -> None:
        self.seed = seed
        self._rng = random.Random(seed ^ 0x5A3C91E7)
        self.pricing = base_pricing.perturbed(self._rng)
        self.policy = policy or load_policy()
        self.simulator = ReplaySimulator(
            pricing=self.pricing,
            policy=self.policy,
            salt=f"canary-{seed}",
        )
        # Pre-draw deterministic cloud-state perturbation deltas per cloud
        self._error_bumps: dict[CloudName, float] = {
            CloudName.AWS: self._rng.uniform(0.0, 0.01),
            CloudName.GCP: self._rng.uniform(0.0, 0.01),
        }
        self._cold_mults: dict[CloudName, float] = {
            CloudName.AWS: self._rng.uniform(0.8, 1.5),
            CloudName.GCP: self._rng.uniform(0.8, 1.5),
        }

    def perturb_states(self, cloud_states: dict[CloudName, CloudState]) -> dict[CloudName, CloudState]:
        perturbed: dict[CloudName, CloudState] = {}
        for cname, st in cloud_states.items():
            err_bump = self._error_bumps.get(cname, 0.005)
            cold_mult = self._cold_mults.get(cname, 1.0)
            perturbed[cname] = st.model_copy(
                update={
                    "error_rate": min(1.0, round(st.error_rate + err_bump, 5)),
                    "cold_start_rate": min(1.0, round(st.cold_start_rate * cold_mult, 5)),
                }
            )
        return perturbed

    def observe_detailed(
        self,
        canary_events: list[RequestFeature],
        control_events: list[RequestFeature],
        candidate_cfg: RouterConfig,
        baseline_cfg: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
        *,
        trusted: set[str] | None = None,
        window_sec: float = 10.0,
    ) -> CanaryObservation:
        """Execute candidate on future canary slice and baseline on control slice without labels."""
        p_states = self.perturb_states(cloud_states)

        if canary_events and control_events:
            total_events = len(canary_events) + len(control_events)
            c_ev, b_ev = canary_events, control_events
        elif control_events:
            total_events = len(control_events)
            c_ev = control_events[: max(1, len(control_events) // 10)]
            b_ev = control_events
        else:
            total_events = len(canary_events)
            c_ev = canary_events
            b_ev = canary_events

        scale_c = (total_events / len(c_ev)) if (c_ev and total_events > 0) else 1.0
        scale_b = (total_events / len(b_ev)) if (b_ev and total_events > 0) else 1.0

        canary_metrics = self.simulator.simulate_config(
            c_ev, candidate_cfg, p_states, trusted=trusted, window_sec=window_sec, rate_scale=scale_c
        )
        control_metrics = self.simulator.simulate_config(
            b_ev, baseline_cfg, p_states, trusted=trusted, window_sec=window_sec, rate_scale=scale_b
        )

        # Normalize canary/control total cost to full-window scale for apples-to-apples comparison
        if c_ev and total_events > 0:
            canary_metrics = canary_metrics.model_copy(
                update={
                    "total_cost_usd": round(canary_metrics.total_cost_usd * scale_c, 6),
                    "attack_cost_usd": round(canary_metrics.attack_cost_usd * scale_c, 6),
                }
            )
        if b_ev and total_events > 0:
            control_metrics = control_metrics.model_copy(
                update={
                    "total_cost_usd": round(control_metrics.total_cost_usd * scale_b, 6),
                    "attack_cost_usd": round(control_metrics.attack_cost_usd * scale_b, 6),
                }
            )

        n_t_can = (
            sum(1 for e in c_ev if resolve_identity_hash(e) in trusted)
            if trusted is not None
            else 0
        )
        n_t_ctl = (
            sum(1 for e in b_ev if resolve_identity_hash(e) in trusted)
            if trusted is not None
            else 0
        )

        return CanaryObservation(
            canary_metrics=canary_metrics,
            control_metrics=control_metrics,
            trusted_success_control=control_metrics.trusted_success_rate,
            trusted_success_canary=canary_metrics.trusted_success_rate,
            n_trusted_canary=n_t_can,
            n_trusted_control=n_t_ctl,
        )

    def observe(
        self,
        canary_events: list[RequestFeature],
        control_events: list[RequestFeature],
        candidate_cfg: RouterConfig,
        baseline_cfg: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
        *,
        trusted: set[str] | None = None,
        window_sec: float = 10.0,
    ) -> ReplayMetrics:
        """Return observed ReplayMetrics for the canary slice."""
        return self.observe_detailed(
            canary_events,
            control_events,
            candidate_cfg,
            baseline_cfg,
            cloud_states,
            trusted=trusted,
            window_sec=window_sec,
        ).canary_metrics
