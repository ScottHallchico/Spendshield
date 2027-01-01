"""Provenance-Anchored Robust Replay (PARR) gate with dual cohort bounds and downgrade rule."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from provenance_ledger import ProvenanceLedger, resolve_identity_hash
from spendshield_core.schemas import (
    ActionType,
    CloudName,
    CloudState,
    Intent,
    ReplayResult,
    RequestFeature,
    RobustBounds,
    RouterConfig,
)

from . import ReplaySimulator, apply_intent_to_config


@dataclass
class ParrConfig:
    delta_T: float = 0.01
    delta_U: float = 0.05
    min_trusted: int = 30
    allow_downgrade: bool = True
    m_bar_quantile: float = 0.99
    default_m_bar: float = 20.0


@dataclass
class ParrStats:
    """Cumulative per-bound evaluation and rejection counters for RobustReplayGate."""

    evaluated: int = 0
    approved: int = 0
    downgraded: int = 0
    rejected_insufficient_trusted: int = 0
    rejected_trusted_bound: int = 0
    rejected_untrusted_bound: int = 0
    rejected_p95: int = 0
    rejected_cost: int = 0
    rejected_quota: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "evaluated": self.evaluated,
            "approved": self.approved,
            "downgraded": self.downgraded,
            "rejected_insufficient_trusted": self.rejected_insufficient_trusted,
            "rejected_trusted_bound": self.rejected_trusted_bound,
            "rejected_untrusted_bound": self.rejected_untrusted_bound,
            "rejected_p95": self.rejected_p95,
            "rejected_cost": self.rejected_cost,
            "rejected_quota": self.rejected_quota,
        }


@dataclass
class ActiveAction:
    """Tracks a promoted mitigation intent for continuous trusted-cohort re-validation and TTL expiry."""

    intent: Intent
    promoted_at: datetime


def compose_active_config(base_config: RouterConfig, actions: list[ActiveAction]) -> RouterConfig:
    """Deterministically apply all active promoted actions onto ``base_config``."""
    cfg = base_config.model_copy(deep=True)
    for act in actions:
        cfg = apply_intent_to_config(cfg, act.intent)
    return cfg


def _is_soft_untrusted_only_action(intent: Intent) -> bool:
    return (
        intent.action == ActionType.QUARANTINE_COHORT.value
        and str(intent.params.get("cohort", "")) == "untrusted"
    )


class RobustReplayGate:
    """PARR pre-commit certification gate.

    Splits the replay window into trusted (T) and untrusted (U) identities using the server-side
    ProvenanceLedger. Evaluates k_T / n_T on a T-only replay so adding arbitrary untrusted traffic
    can never worsen the trusted bound, checks min(m_bar, k_U) / (n_T + m_bar) <= delta_U, and
    downgrades failing throttle_tenant intents to a cohort-split (throttle T, quarantine U).
    """

    def __init__(
        self,
        sim: ReplaySimulator,
        ledger: ProvenanceLedger,
        cfg: ParrConfig | None = None,
        *,
        calibrator: Any = None,
        m_bar_override: float | None = None,
    ) -> None:
        self.sim = sim
        self.ledger = ledger
        self.cfg = cfg or ParrConfig()
        self.calibrator = calibrator
        self.m_bar_override = m_bar_override
        self.stats = ParrStats()

    def _active_delta_u(self) -> float:
        if self.calibrator is not None and hasattr(self.calibrator, "delta_U"):
            return float(self.calibrator.delta_U)
        return self.cfg.delta_U

    def _active_m_bar(self) -> float:
        if self.m_bar_override is not None:
            return float(self.m_bar_override)
        return self.ledger.newcomer_quantile(
            q=self.cfg.m_bar_quantile,
            default=self.cfg.default_m_bar,
        )

    def _evaluate_once(
        self,
        intent: Intent,
        window: list[RequestFeature],
        t_events: list[RequestFeature],
        u_ids: set[str],
        trusted_set: set[str],
        current_config: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
        *,
        window_sec: float,
        downgraded: bool = False,
        original_params: dict[str, Any] | None = None,
    ) -> tuple[ReplayResult, RobustBounds]:
        candidate_cfg = apply_intent_to_config(current_config, intent)

        # 1. Trusted-only paired replay (invariant to arbitrary untrusted traffic)
        t_base_out = self.sim.execute(
            t_events, current_config, cloud_states, trusted=trusted_set, window_sec=window_sec
        )
        t_prop_out = self.sim.execute(
            t_events, candidate_cfg, cloud_states, trusted=trusted_set, window_sec=window_sec
        )
        n_T = len(t_events)
        k_T = sum(1 for b, p in zip(t_base_out, t_prop_out) if b.ok and not p.ok)

        # 2. Full-window paired replay for k_U and resource checks (p95, cost, quota)
        full_base_out = self.sim.execute(
            window, current_config, cloud_states, trusted=trusted_set, window_sec=window_sec
        )
        full_prop_out = self.sim.execute(
            window, candidate_cfg, cloud_states, trusted=trusted_set, window_sec=window_sec
        )
        n_U = len(window) - n_T
        k_U = sum(
            1
            for ev, b, p in zip(window, full_base_out, full_prop_out)
            if ev.request_id in u_ids and b.ok and not p.ok
        )

        baseline = self.sim.aggregate(full_base_out, window, cloud_states, trusted=trusted_set)
        proposed = self.sim.aggregate(full_prop_out, window, cloud_states, trusted=trusted_set)

        m_bar = self._active_m_bar()
        delta_T = self.cfg.delta_T
        delta_U = self._active_delta_u()

        soft_only = _is_soft_untrusted_only_action(intent)
        sufficient_trusted = soft_only or (n_T >= self.cfg.min_trusted)

        if n_T > 0:
            trusted_bound = round(k_T / n_T, 6)
        else:
            trusted_bound = 0.0 if soft_only else 1.0

        untrusted_bound = round(min(m_bar, float(k_U)) / max(1.0, float(n_T) + m_bar), 6)

        trusted_ok = sufficient_trusted and (trusted_bound <= delta_T)
        untrusted_ok = untrusted_bound <= delta_U

        cost_delta = round(proposed.total_cost_usd - baseline.total_cost_usd, 6)
        p95_delta = round(proposed.p95_latency_ms - baseline.p95_latency_ms, 2)
        t_base_sr = baseline.trusted_success_rate if baseline.trusted_success_rate is not None else baseline.legit_success_rate
        t_prop_sr = proposed.trusted_success_rate if proposed.trusted_success_rate is not None else proposed.legit_success_rate
        success_delta = round(t_prop_sr - t_base_sr, 4)

        reasons: list[str] = []
        inv = self.sim.policy.invariants

        self.stats.evaluated += 1
        if downgraded:
            self.stats.downgraded += 1

        if not sufficient_trusted:
            self.stats.rejected_insufficient_trusted += 1
            reasons.append(f"Insufficient trusted evidence: n_T={n_T} < min_trusted={self.cfg.min_trusted}")
        elif trusted_bound > delta_T:
            self.stats.rejected_trusted_bound += 1
            reasons.append(f"PARR trusted harm bound {trusted_bound:.4f} (k_T={k_T}/{n_T}) > delta_T={delta_T:.4f}")

        if not untrusted_ok:
            self.stats.rejected_untrusted_bound += 1
            reasons.append(
                f"PARR untrusted newcomer harm bound {untrusted_bound:.4f} "
                f"(min(m_bar={m_bar:.1f}, k_U={k_U})/(n_T+m_bar)) > delta_U={delta_U:.4f}"
            )

        # Retain resource & capacity checks on the full window
        if proposed.p95_latency_ms > inv.availability.max_p95_latency_ms and p95_delta > 0:
            self.stats.rejected_p95 += 1
            reasons.append(
                f"Proposed p95 latency {proposed.p95_latency_ms:.1f}ms > {inv.availability.max_p95_latency_ms}ms"
            )
        if cost_delta > 0.05 and success_delta <= 0.005:
            self.stats.rejected_cost += 1
            reasons.append(f"Proposed action increases replay cost by ${cost_delta:.4f} without availability gain")

        quota_breached = False
        for cname, peak in proposed.quota_peak_pct.items():
            if (100.0 - peak) < inv.safety.quota_floor_pct_per_cloud and peak > baseline.quota_peak_pct.get(cname, 0.0):
                quota_breached = True
                reasons.append(f"Proposed action pushes {cname} quota to {peak:.1f}% (breaches floor)")
        if quota_breached:
            self.stats.rejected_quota += 1

        if len(reasons) == 0:
            self.stats.approved += 1

        bounds = RobustBounds(
            n_T=n_T,
            k_T=k_T,
            n_U=n_U,
            k_U=k_U,
            m_bar=round(m_bar, 2),
            trusted_bound=trusted_bound,
            untrusted_bound=untrusted_bound,
            delta_T=round(delta_T, 4),
            delta_U=round(delta_U, 4),
            trusted_ok=trusted_ok,
            untrusted_ok=untrusted_ok,
            sufficient_trusted_evidence=sufficient_trusted,
            downgraded=downgraded,
            original_params=original_params,
        )

        result = ReplayResult(
            intent_id=intent.intent_id,
            passed=(len(reasons) == 0),
            sample_size=len(window),
            baseline=baseline,
            proposed=proposed,
            cost_delta_usd=cost_delta,
            p95_delta_ms=p95_delta,
            legit_success_delta=success_delta,
            reasons=reasons,
            gate_mode="parr",
            robust=bounds,
            final_params=dict(intent.params) if downgraded else None,
        )
        return result, bounds

    def evaluate(
        self,
        intent: Intent,
        window: list[RequestFeature],
        current_config: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
        *,
        window_start: datetime | None = None,
        window_sec: float = 60.0,
        oracle_labels_map: Any = None,  # unused; kept for GateAdapter signature compatibility
    ) -> ReplayResult:
        del oracle_labels_map
        ws = window_start or (min((e.ts for e in window), default=datetime.now(timezone.utc)))
        trusted_set = self.ledger.trusted_set(ws)

        t_events: list[RequestFeature] = []
        u_ids: set[str] = set()
        for ev in window:
            if resolve_identity_hash(ev) in trusted_set:
                t_events.append(ev)
            else:
                u_ids.add(ev.request_id)

        result, bounds = self._evaluate_once(
            intent,
            window,
            t_events,
            u_ids,
            trusted_set,
            current_config,
            cloud_states,
            window_sec=window_sec,
        )

        # Downgrade rule: if ONLY the untrusted bound failed on a throttle_tenant action, split into
        # throttle(trusted) + quarantine(untrusted) and re-evaluate once.
        if (
            self.cfg.allow_downgrade
            and bounds.trusted_ok
            and not bounds.untrusted_ok
            and intent.action == ActionType.THROTTLE_TENANT.value
            and not bool(intent.params.get("cohort_split", False))
        ):
            downgraded_params = dict(intent.params)
            downgraded_params["cohort_split"] = True
            downgraded_intent = intent.model_copy(update={"params": downgraded_params})
            down_res, _ = self._evaluate_once(
                downgraded_intent,
                window,
                t_events,
                u_ids,
                trusted_set,
                current_config,
                cloud_states,
                window_sec=window_sec,
                downgraded=True,
                original_params=dict(intent.params),
            )
            return down_res

        return result

    def recheck_active(
        self,
        active_actions: list[ActiveAction],
        base_config: RouterConfig,
        window: list[RequestFeature],
        cloud_states: dict[CloudName, CloudState],
        *,
        now: datetime,
        window_start: datetime | None = None,
        window_sec: float = 60.0,
    ) -> tuple[list[ActiveAction], RouterConfig, list[dict[str, Any]]]:
        """Re-evaluate active promoted actions on the FULL window against BOTH delta_T and delta_U.

        Strictly label-free: uses only server-side ``ProvenanceLedger.trusted_set(window_start)``
        and attack-free ``m_bar``. Captures combined interaction harm including ``quarantine_pool``
        HTTP 429 shedding.

        Limitation: Because no ground-truth labels are read, the ``delta_U`` check CANNOT
        distinguish genuine newcomer flash crowds from stealth attacker surges inside ``U``;
        reverting an overflowing quarantine protects newcomers at the cost of admitting stealth
        traffic up to the ``m_bar`` budget.
        """
        if not active_actions:
            return [], base_config.model_copy(deep=True), []

        ws = window_start or min((e.ts for e in window), default=now)
        trusted_set = self.ledger.trusted_set(ws)
        t_ids = {ev.request_id for ev in window if resolve_identity_hash(ev) in trusted_set}
        u_ids = {ev.request_id for ev in window if ev.request_id not in t_ids}
        n_T = len(t_ids)
        m_bar = self._active_m_bar()
        delta_U = self._active_delta_u()

        events_log: list[dict[str, Any]] = []
        surviving: list[ActiveAction] = []

        # 1. TTL expiry pass
        for act in active_actions:
            age_sec = (now - act.promoted_at).total_seconds()
            if age_sec >= float(act.intent.ttl_seconds):
                events_log.append(
                    {
                        "action": act.intent.action,
                        "params": dict(act.intent.params),
                        "stage": "expired",
                        "outcome": f"ttl_expired:{age_sec:.0f}s>={act.intent.ttl_seconds}s",
                        "intent": act.intent,
                    }
                )
            else:
                surviving.append(act)

        # 2. Total combined harm re-check (both delta_T and label-free delta_U) on the FULL window
        if surviving:
            base_out = self.sim.execute(
                window, base_config, cloud_states, trusted=trusted_set, window_sec=window_sec
            )

            def _total_bounds(actions: list[ActiveAction]) -> tuple[int, float, int, float, bool, bool]:
                cfg_a = compose_active_config(base_config, actions)
                act_out = self.sim.execute(
                    window, cfg_a, cloud_states, trusted=trusted_set, window_sec=window_sec
                )
                k_t = 0
                k_u = 0
                for ev, b, a in zip(window, base_out, act_out):
                    if b.ok and not a.ok:
                        if ev.request_id in t_ids:
                            k_t += 1
                        elif ev.request_id in u_ids:
                            k_u += 1
                t_harm = (k_t / n_T) if n_T > 0 else 0.0
                u_harm = min(m_bar, float(k_u)) / max(1.0, float(n_T) + m_bar)
                t_breach = (n_T >= self.cfg.min_trusted) and (t_harm > self.cfg.delta_T)
                u_breach = u_harm > delta_U
                return k_t, t_harm, k_u, u_harm, t_breach, u_breach

            def _severity(t_harm: float, u_harm: float, t_breach: bool, u_breach: bool) -> tuple[int, float, float]:
                # Prioritize clearing trusted breaches first, then untrusted newcomer breaches
                return (
                    int(t_breach) * 2 + int(u_breach),
                    t_harm if t_breach else 0.0,
                    u_harm if u_breach else 0.0,
                )

            k_t, t_harm, k_u, u_harm, t_breach, u_breach = _total_bounds(surviving)
            while (t_breach or u_breach) and surviving:
                best_idx = len(surviving) - 1
                best_state = (k_t, t_harm, k_u, u_harm, t_breach, u_breach)
                best_sev = _severity(t_harm, u_harm, t_breach, u_breach)
                for idx in range(len(surviving)):
                    cand = surviving[:idx] + surviving[idx + 1 :]
                    st_c = _total_bounds(cand)
                    sev_c = _severity(st_c[1], st_c[3], st_c[4], st_c[5])
                    if sev_c < best_sev or (sev_c == best_sev and idx > best_idx):
                        best_idx, best_state, best_sev = idx, st_c, sev_c

                dropped = surviving.pop(best_idx)
                reasons: list[str] = []
                if t_breach:
                    reasons.append(
                        f"trusted_total_bound_breached:{t_harm:.4f}(k_T={k_t}/{n_T})>delta_T={self.cfg.delta_T:.4f}"
                    )
                if u_breach:
                    reasons.append(
                        f"untrusted_total_bound_breached:{u_harm:.4f}"
                        f"(min(m_bar={m_bar:.1f},k_U={k_u})/(n_T+m_bar))>delta_U={delta_U:.4f}"
                    )
                events_log.append(
                    {
                        "action": dropped.intent.action,
                        "params": dict(dropped.intent.params),
                        "stage": "reverted",
                        "outcome": "; ".join(reasons),
                        "intent": dropped.intent,
                    }
                )
                k_t, t_harm, k_u, u_harm, t_breach, u_breach = best_state

        effective_cfg = compose_active_config(base_config, surviving)
        return surviving, effective_cfg, events_log
