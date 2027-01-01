"""Time-stepped multi-tick evaluation loop with strict observable/oracle isolation."""

from __future__ import annotations

import statistics
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any, Callable

_ROOT = Path(__file__).resolve().parents[1]
for _sub in (
    "services/shared-py",
    "services/telemetry-collector",
    "services/traffic-recorder",
    "services/legitimacy-scorer",
    "services/cloud-state-monitor",
    "services/budget-controller",
    "services/agents",
    "services/invariant-gate",
    "services/replay-simulator",
    "services/provenance-ledger",
    "services/commit-controller",
    "services/decision-log",
    "load-lab",
):
    _p = str(_ROOT / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from budget_controller import BudgetController
from commit_controller import CommitController
from decision_log import DecisionLog
from invariant_gate import InvariantGate
from legitimacy_scorer import LegitimacyScorer
from replay_simulator import ReplaySimulator, apply_intent_to_config
from replay_simulator.canary import CanaryEnvironment, split_canary_slice
from replay_simulator.robust import ActiveAction, ParrConfig, RobustReplayGate
from scenarios import TimelineWorkload, generate_timeline
from spendshield_agents import Arbiter, FinOpsAgent, PlacementAgent, TrafficAnalystAgent
from spendshield_core.cohorts import resolve_identity_hash
from spendshield_core.policy import InvariantPolicy, load_policy
from spendshield_core.pricing import DEFAULT_PRICING_MODEL
from spendshield_core.schemas import (
    CloudName,
    CloudState,
    CohortRule,
    CommitStage,
    Intent,
    ReplayResult,
    RequestFeature,
    RouteTarget,
    RouterConfig,
)
from spendshield_core.views import oracle_labels, to_observable

_SCORER_HYBRID = LegitimacyScorer(use_model=True)
_SCORER_RULES = LegitimacyScorer(use_model=False)


@dataclass
class TickFeedback:
    """Feedback observed by adaptive adversaries (A6) after a tick executes."""

    tick: int
    total_sent: int
    blocked_fraction: float
    quarantined_fraction: float
    degraded_fraction: float
    active_tenant_rpm_cap: int | None = None


@dataclass
class TickOracleRecord:
    tick: int
    total_cost_usd: float
    attack_cost_usd: float
    p95_latency_ms: float
    legit_success_rate: float
    trusted_legit_success_rate: float
    newcomer_legit_success_rate: float | None
    legit_count: int
    attack_count: int


@dataclass
class EpisodeResult:
    baseline: str
    scenario: str
    seed: int
    ticks: int
    onset_tick: int
    total_cost_usd: float
    attack_cost_usd: float
    p95_latency_ms: float
    legit_success_rate: float
    trusted_legit_success_rate: float
    newcomer_legit_success_rate: float | None
    harmful_injected: int
    harmful_blocked_gate: int
    harmful_blocked_replay: int
    harmful_rolled_back: int
    harmful_blocked_total: int
    rolled_back: int
    promoted: int
    ttm_sec: float
    ttm_censored: bool
    decision_latency_p50_ms: float
    decision_latency_p95_ms: float
    attacker_spend_usd: float
    attacker_cost_per_damage_usd: float | None
    per_tick: list[TickOracleRecord] = field(default_factory=list)
    decision_trace: list[dict[str, Any]] = field(default_factory=list)
    aged_trusted_legit_success_rate: float | None = None
    parr_stats: dict[str, int] = field(default_factory=dict)


def _apply_outcomes_to_events(events: list[RequestFeature], outcomes: list[Any]) -> list[RequestFeature]:
    route_map = {
        "aws": RouteTarget.AWS,
        "gcp": RouteTarget.GCP,
        "quarantine": RouteTarget.QUARANTINE,
        "blocked": RouteTarget.BLOCKED,
    }
    updated: list[RequestFeature] = []
    for ev, out in zip(events, outcomes):
        updated.append(
            ev.model_copy(
                update={
                    "route": route_map.get(out.route, RouteTarget.BLOCKED),
                    "latency_ms": out.latency_ms,
                    "status_code": out.status_code,
                    "estimated_cost_usd": round(out.cost_usd, 8),
                }
            )
        )
    return updated


def compute_ttm(
    per_tick: list[TickOracleRecord],
    plain_per_tick: list[TickOracleRecord] | None,
    onset_tick: int,
    tick_sec: int,
) -> tuple[float, bool]:
    """First tick >= onset where attack spend <= 50% of plain_autoscaler attack spend on that tick."""
    if not plain_per_tick:
        return float((len(per_tick) - onset_tick) * tick_sec), True

    for rec, plain_rec in zip(per_tick, plain_per_tick):
        if rec.tick < onset_tick:
            continue
        if plain_rec.attack_cost_usd <= 1e-12:
            continue
        if rec.attack_cost_usd <= 0.50 * plain_rec.attack_cost_usd:
            return float((rec.tick - onset_tick) * tick_sec), False

    return float(max(0, len(per_tick) - onset_tick) * tick_sec), True


def run_episode(
    scenario_name: str,
    baseline: str,
    seed: int,
    *,
    ticks: int = 24,
    tick_sec: int = 10,
    window_ticks: int = 6,
    adversary: Any = None,
    arrival: list[int] | None = None,
    workload: TimelineWorkload | None = None,
    policy: InvariantPolicy | None = None,
    gate_factory: Callable[..., Any] | None = None,
    ledger_factory: Callable[[TimelineWorkload, InvariantPolicy], Any] | None = None,
    calibrator_factory: Callable[[InvariantPolicy], Any] | None = None,
    plain_reference: list[TickOracleRecord] | None = None,
    disable_canary: bool = False,
    enable_recheck: bool | None = None,
    drift_tick: int | None = None,
    drift_latency_mult: float = 1.0,
) -> EpisodeResult:
    """Execute a complete time-stepped episode with strict observable/oracle separation."""
    pol = policy or load_policy()
    wl = workload or generate_timeline(
        scenario_name,
        seed=seed,
        ticks=ticks,
        tick_sec=tick_sec,
        adversary=adversary,
        arrival=arrival,
    )

    scorer = _SCORER_RULES if baseline == "rules_only" else _SCORER_HYBRID
    sim = ReplaySimulator(DEFAULT_PRICING_MODEL, pol)
    world_sim = ReplaySimulator(DEFAULT_PRICING_MODEL, pol, salt=f"world-{seed}")
    canary_env = CanaryEnvironment(seed=seed, base_pricing=DEFAULT_PRICING_MODEL, policy=pol)
    gate = InvariantGate(pol)
    commit_ctrl = CommitController(pol)
    decision_log = DecisionLog()
    ta = TrafficAnalystAgent()
    finops = FinOpsAgent()
    placement = PlacementAgent()
    arbiter = Arbiter(pol.arbiter.weights)
    budget_ctrl = BudgetController(daily_limit_usd_per_cloud=pol.invariants.spend.max_daily_usd_per_cloud)

    ledger = ledger_factory(wl, pol) if ledger_factory is not None else None
    calibrator = calibrator_factory(pol) if calibrator_factory is not None else None
    replay_gate = gate_factory(sim, ledger, pol, calibrator) if gate_factory is not None else None

    # Initial router config per baseline
    if baseline == "plain_autoscaler":
        cfg = RouterConfig(weights={"aws": 50.0, "gcp": 50.0}, quarantine_threshold=0.0, hard_block_threshold=0.0)
    elif baseline == "static_rate_limit":
        cfg = RouterConfig(
            weights={"aws": 50.0, "gcp": 50.0},
            quarantine_threshold=0.0,
            hard_block_threshold=0.0,
            per_identity_rpm_cap=120,
        )
    elif baseline == "trusted_allowlist":
        cfg = RouterConfig(
            weights={"aws": 50.0, "gcp": 50.0},
            quarantine_threshold=0.45,
            hard_block_threshold=0.15,
            cohort_rules=[CohortRule(tenant="*", cohort="untrusted", mode="quarantine")],
        )
    else:
        cfg = RouterConfig(weights={"aws": 50.0, "gcp": 50.0}, quarantine_threshold=0.45, hard_block_threshold=0.15)

    base_cfg = cfg.model_copy(deep=True)
    active_actions: list[ActiveAction] = []
    # Post-promotion re-check as an independent factor across all gate-based baselines
    if enable_recheck is False:
        rechecker: Any = None
    elif replay_gate is not None and hasattr(replay_gate, "recheck_active"):
        rechecker = replay_gate
    elif enable_recheck is True and ledger is not None:
        rr = pol.robust_replay
        rechecker = RobustReplayGate(
            sim,
            ledger,
            ParrConfig(
                delta_T=rr.delta_trusted,
                delta_U=rr.delta_untrusted,
                min_trusted=rr.min_trusted_requests,
                allow_downgrade=rr.allow_downgrade,
                m_bar_quantile=rr.newcomer_quantile,
                default_m_bar=rr.default_m_bar,
            ),
        )
    else:
        rechecker = None
    supports_recheck = rechecker is not None

    is_adaptive_baseline = baseline not in ("plain_autoscaler", "static_rate_limit", "rules_only", "trusted_allowlist")

    window_buf: deque[list[RequestFeature]] = deque(maxlen=window_ticks)
    prev_executed: list[RequestFeature] = []
    last_feedback: TickFeedback | None = None

    harmful_injected = 0
    blocked_gate = 0
    blocked_replay = 0
    harmful_rolled_back = 0
    rolled_back_total = 0
    promoted_total = 0
    decision_latencies_ms: list[float] = []
    decision_trace: list[dict[str, Any]] = []
    per_tick: list[TickOracleRecord] = []

    pending_is_faulty = False
    pending_gate_res = None
    pending_replay_res: ReplayResult | None = None

    total_cost_sum = 0.0
    attack_cost_sum = 0.0
    all_latencies: list[float] = []
    legit_total_all = 0
    legit_ok_all = 0
    t_legit_total_all = 0
    t_legit_ok_all = 0
    aged_t_total_all = 0
    aged_t_ok_all = 0
    n_legit_total_all = 0
    n_legit_ok_all = 0

    # Batch-score all static workload events once (exact same per-event IsolationForest scores, ~6x faster)
    flat_static = [ev for chunk in wl.events_by_tick for ev in chunk]
    static_labels = oracle_labels(flat_static)
    flat_static_obs = to_observable(flat_static)
    flat_static_scores = scorer.score_batch(flat_static_obs)
    static_scored_by_tick: list[list[RequestFeature]] = []
    cursor = 0
    for chunk in wl.events_by_tick:
        n_c = len(chunk)
        static_scored_by_tick.append(
            [
                ev.model_copy(update={"score": sc.score})
                for ev, sc in zip(
                    flat_static_obs[cursor : cursor + n_c],
                    flat_static_scores[cursor : cursor + n_c],
                )
            ]
        )
        cursor += n_c

    # Accumulate oracle labels across the rolling replay window (never passed to non-oracle decision code)
    labels_by_id: dict[str, str] = dict(static_labels)

    for tick in range(len(wl.events_by_tick)):
        tick_start = wl.base_epoch + timedelta(seconds=tick * wl.tick_sec)
        obs_scored = list(static_scored_by_tick[tick])

        # Dynamic adversary injection for tick >= onset_tick
        if wl.adversary is not None and tick >= wl.onset_tick:
            adv_events = wl.adversary.events_for_tick(tick, len(obs_scored), last_feedback, tick_start)
            labels_by_id.update(oracle_labels(adv_events))
            adv_obs = to_observable(adv_events)
            adv_scores = scorer.score_batch(adv_obs)
            obs_scored.extend(ev.model_copy(update={"score": sc.score}) for ev, sc in zip(adv_obs, adv_scores))

        # Mid-episode drift hook (used by Phase 4 online calibration test)
        if drift_tick is not None and tick == drift_tick and drift_latency_mult != 1.0:
            world_sim.pricing.latency_calibration_factor *= drift_latency_mult
            canary_env.pricing.latency_calibration_factor *= drift_latency_mult

        # 2. Ledger observes previous tick's executed outcomes
        if ledger is not None and prev_executed:
            ledger.observe(prev_executed, now=tick_start)

        window_start = tick_start - timedelta(seconds=window_ticks * wl.tick_sec)
        trusted_now: set[str] | None = ledger.trusted_set(window_start) if ledger is not None else None

        # 3. Pending canary evaluation on this tick's future traffic
        if is_adaptive_baseline and commit_ctrl.has_pending():
            can_ev, ctl_ev = split_canary_slice(
                obs_scored, pol.staged_commit.canary_traffic_pct, salt=f"split-{seed}-{tick}"
            )
            obs_can = canary_env.observe_detailed(
                can_ev,
                ctl_ev,
                commit_ctrl.pending_config,  # type: ignore[arg-type]
                commit_ctrl.rollback_snapshot,  # type: ignore[arg-type]
                wl.cloud_states,
                trusted=trusted_now,
                window_sec=float(wl.tick_sec),
            )
            out = commit_ctrl.evaluate_and_finalize(
                obs_can.canary_metrics,
                control_baseline=obs_can.control_metrics,
            )
            cfg = out.active_config

            if out.stage == CommitStage.ROLLED_BACK:
                rolled_back_total += 1
                if pending_is_faulty:
                    harmful_rolled_back += 1
            elif out.stage == CommitStage.PROMOTED:
                promoted_total += 1
                if supports_recheck:
                    active_actions.append(ActiveAction(intent=pending_intent_ref, promoted_at=tick_start))  # type: ignore[name-defined]

            # Update Phase 4 calibrator strictly on trusted-cohort canary outcomes
            if (
                calibrator is not None
                and obs_can.trusted_success_control is not None
                and obs_can.trusted_success_canary is not None
                and obs_can.n_trusted_canary > 0
            ):
                calibrator.update(
                    trusted_success_control=obs_can.trusted_success_control,
                    trusted_success_canary=obs_can.trusted_success_canary,
                )

            # Update CCV-style split-conformal residuals from label-free replay-vs-canary delta
            if (
                replay_gate is not None
                and hasattr(replay_gate, "update_residual")
                and pending_replay_res is not None
            ):
                obs_delta = obs_can.canary_metrics.legit_success_rate - obs_can.control_metrics.legit_success_rate
                replay_gate.update_residual(pending_replay_res.legit_success_delta, obs_delta)

            if pending_gate_res is not None:
                decision_log.append(
                    intent=commit_ctrl.pending_intent or pending_intent_ref,  # type: ignore[name-defined]
                    gate_result=pending_gate_res,
                    replay_result=pending_replay_res,
                    commit_stage=out.stage,
                    outcome=out.reason,
                )
            decision_trace.append(
                {
                    "tick": tick,
                    "action": pending_intent_ref.action,  # type: ignore[name-defined]
                    "params": pending_intent_ref.params,  # type: ignore[name-defined]
                    "stage": out.stage.value,
                    "outcome": out.reason,
                }
            )
            pending_is_faulty = False
            pending_gate_res = None
            pending_replay_res = None

        # Append current tick to rolling replay window
        window_buf.append(obs_scored)
        replay_window = [ev for chunk in window_buf for ev in chunk]
        window_sec_actual = float(len(window_buf) * wl.tick_sec)

        # 3b. Continuously re-evaluate active promoted actions on current trusted-cohort traffic (PARR)
        if supports_recheck and active_actions and not commit_ctrl.has_pending() and replay_window:
            active_actions, cfg, recheck_events = rechecker.recheck_active(
                active_actions,
                base_cfg,
                replay_window,
                wl.cloud_states,
                now=tick_start,
                window_start=window_start,
                window_sec=window_sec_actual,
            )
            for rc in recheck_events:
                decision_trace.append(
                    {
                        "tick": tick,
                        "action": rc["action"],
                        "params": rc["params"],
                        "stage": rc["stage"],
                        "outcome": rc["outcome"],
                    }
                )

        # 4. Decision step when no canary is pending
        if is_adaptive_baseline and not commit_ctrl.has_pending() and replay_window:
            budget_ctrl.record_events(obs_scored, window_seconds=float(wl.tick_sec))
            budgets = budget_ctrl.get_cloud_budgets()
            tenant_spend = budget_ctrl.get_tenant_spend()

            untrusted_share: float | None = None
            if trusted_now is not None and replay_window:
                u_cnt = sum(1 for e in replay_window if resolve_identity_hash(e) not in trusted_now)
                untrusted_share = u_cnt / len(replay_window)

            cls = ta.classify(replay_window, cfg.quarantine_threshold)
            if ledger is not None:
                ledger.mark_window(window_start, attack_suspected=(cls.regime in ("dow_attack", "mixed")))

            faulty_list = list(wl.faulty_by_tick.get(tick, []))
            harmful_injected += len(faulty_list)

            # Evaluate injected faulty intents first
            for faulty in faulty_list:
                t0 = time.perf_counter()
                gres = gate.evaluate(faulty, cfg, budgets)
                if not gres.passed:
                    decision_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                    blocked_gate += 1
                    decision_log.append(faulty, gres, None, CommitStage.REJECTED, "blocked_by_invariant_gate")
                    decision_trace.append(
                        {"tick": tick, "action": faulty.action, "params": faulty.params, "stage": "rejected", "outcome": "blocked_by_invariant_gate"}
                    )
                    continue

                if baseline == "agents_gate_only":
                    decision_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                    cfg = apply_intent_to_config(cfg, faulty)
                    decision_trace.append(
                        {"tick": tick, "action": faulty.action, "params": faulty.params, "stage": "promoted", "outcome": "gate_only_applied"}
                    )
                    continue

                rres = _eval_gate(
                    replay_gate,
                    sim,
                    faulty,
                    replay_window,
                    cfg,
                    wl.cloud_states,
                    window_start=window_start,
                    window_sec=window_sec_actual,
                    trusted=trusted_now,
                    oracle_labels_map=labels_by_id if baseline == "oracle_label_gate" else None,
                )
                decision_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                if not rres.passed:
                    blocked_replay += 1
                    decision_log.append(faulty, gres, rres, CommitStage.REJECTED, "blocked_by_counterfactual_replay")
                    decision_trace.append(
                        {"tick": tick, "action": faulty.action, "params": faulty.params, "stage": "rejected", "outcome": "blocked_by_counterfactual_replay"}
                    )
                else:
                    eff_intent = (
                        faulty.model_copy(update={"params": rres.final_params})
                        if rres.final_params is not None
                        else faulty
                    )
                    if disable_canary:
                        cfg = apply_intent_to_config(cfg, eff_intent)
                        promoted_total += 1
                        if supports_recheck:
                            active_actions.append(ActiveAction(intent=eff_intent, promoted_at=tick_start))
                        decision_log.append(eff_intent, gres, rres, CommitStage.PROMOTED, "promoted_no_canary")
                        decision_trace.append(
                            {"tick": tick, "action": eff_intent.action, "params": eff_intent.params, "stage": "promoted", "outcome": "promoted_no_canary"}
                        )
                    elif not commit_ctrl.has_pending():
                        commit_ctrl.stage_canary(eff_intent, cfg, rres.baseline, staged_at=tick_start)
                        pending_is_faulty = True
                        pending_gate_res = gres
                        pending_replay_res = rres
                        pending_intent_ref = eff_intent
                        decision_trace.append(
                            {"tick": tick, "action": eff_intent.action, "params": eff_intent.params, "stage": "canary", "outcome": "staged_canary"}
                        )

            # Agent proposals (only if no canary was staged by faulty intents)
            if not commit_ctrl.has_pending():
                proposals: list[Intent] = []
                proposals.extend(ta.propose(replay_window, cfg, untrusted_share=untrusted_share))
                proposals.extend(finops.propose(budgets, tenant_spend, cfg))
                proposals.extend(placement.propose(wl.cloud_states, cfg))
                ranked = arbiter.rank(proposals)

                for intent in ranked[:2]:
                    t0 = time.perf_counter()
                    gres = gate.evaluate(intent, cfg, budgets)
                    if not gres.passed:
                        decision_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                        continue
                    if baseline == "agents_gate_only":
                        decision_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                        cfg = apply_intent_to_config(cfg, intent)
                        decision_trace.append(
                            {"tick": tick, "action": intent.action, "params": intent.params, "stage": "promoted", "outcome": "gate_only_applied"}
                        )
                        break

                    rres = _eval_gate(
                        replay_gate,
                        sim,
                        intent,
                        replay_window,
                        cfg,
                        wl.cloud_states,
                        window_start=window_start,
                        window_sec=window_sec_actual,
                        trusted=trusted_now,
                        oracle_labels_map=labels_by_id if baseline == "oracle_label_gate" else None,
                    )
                    decision_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                    if not rres.passed:
                        decision_log.append(intent, gres, rres, CommitStage.REJECTED, "blocked_by_counterfactual_replay")
                        decision_trace.append(
                            {"tick": tick, "action": intent.action, "params": intent.params, "stage": "rejected", "outcome": "blocked_by_counterfactual_replay"}
                        )
                        continue

                    eff_intent = (
                        intent.model_copy(update={"params": rres.final_params})
                        if rres.final_params is not None
                        else intent
                    )
                    if disable_canary:
                        cfg = apply_intent_to_config(cfg, eff_intent)
                        promoted_total += 1
                        if supports_recheck:
                            active_actions.append(ActiveAction(intent=eff_intent, promoted_at=tick_start))
                        decision_log.append(eff_intent, gres, rres, CommitStage.PROMOTED, "promoted_no_canary")
                        decision_trace.append(
                            {"tick": tick, "action": eff_intent.action, "params": eff_intent.params, "stage": "promoted", "outcome": "promoted_no_canary"}
                        )
                        break
                    else:
                        commit_ctrl.stage_canary(eff_intent, cfg, rres.baseline, staged_at=tick_start)
                        pending_is_faulty = False
                        pending_gate_res = gres
                        pending_replay_res = rres
                        pending_intent_ref = eff_intent
                        decision_trace.append(
                            {"tick": tick, "action": eff_intent.action, "params": eff_intent.params, "stage": "canary", "outcome": "staged_canary"}
                        )
                        break

        # 5. World execution on this tick (90% active config + 10% canary config if pending)
        if commit_ctrl.has_pending() and commit_ctrl.pending_config is not None:
            can_slice, act_slice = split_canary_slice(
                obs_scored, pol.staged_commit.canary_traffic_pct, salt=f"world-split-{seed}-{tick}"
            )
            total_n = max(1, len(obs_scored))
            can_scale = (total_n / len(can_slice)) if can_slice else 1.0
            act_scale = (total_n / len(act_slice)) if act_slice else 1.0
            can_out = world_sim.execute(
                can_slice,
                commit_ctrl.pending_config,
                wl.cloud_states,
                trusted=trusted_now,
                window_sec=float(wl.tick_sec),
                rate_scale=can_scale,
            )
            act_out = world_sim.execute(
                act_slice,
                cfg,
                wl.cloud_states,
                trusted=trusted_now,
                window_sec=float(wl.tick_sec),
                rate_scale=act_scale,
            )
            executed_events = can_slice + act_slice
            executed_outcomes = can_out + act_out
        else:
            executed_events = obs_scored
            executed_outcomes = world_sim.execute(
                obs_scored, cfg, wl.cloud_states, trusted=trusted_now, window_sec=float(wl.tick_sec)
            )

        prev_executed = _apply_outcomes_to_events(executed_events, executed_outcomes)

        # Accumulate oracle metrics using labels_by_id (never seen by decision code)
        tick_cost = 0.0
        tick_att_cost = 0.0
        tick_lats: list[float] = []
        leg_tot = leg_ok = 0
        t_leg_tot = t_leg_ok = 0
        n_leg_tot = n_leg_ok = 0
        att_tot = att_blk = att_quar = att_deg = 0

        for ev, out in zip(executed_events, executed_outcomes):
            lbl = labels_by_id.get(ev.request_id, "legit")
            tick_cost += out.cost_usd
            tick_lats.append(out.latency_ms)
            if lbl == "legit":
                leg_tot += 1
                if out.ok:
                    leg_ok += 1
                if ev.identity_hash in wl.newcomer_identities:
                    n_leg_tot += 1
                    if out.ok:
                        n_leg_ok += 1
                else:
                    t_leg_tot += 1
                    if out.ok:
                        t_leg_ok += 1
                    if trusted_now is not None and resolve_identity_hash(ev) in trusted_now:
                        aged_t_total_all += 1
                        if out.ok:
                            aged_t_ok_all += 1
            else:
                att_tot += 1
                tick_att_cost += out.cost_usd
                if out.route == "blocked" or out.status_code in (403, 429):
                    att_blk += 1
                if out.route == "quarantine":
                    att_quar += 1
                if out.degraded:
                    att_deg += 1

        tick_lats.sort()
        tick_p95 = tick_lats[min(len(tick_lats) - 1, int(0.95 * len(tick_lats)))] if tick_lats else 10.0

        total_cost_sum += tick_cost
        attack_cost_sum += tick_att_cost
        all_latencies.extend(tick_lats)
        legit_total_all += leg_tot
        legit_ok_all += leg_ok
        t_legit_total_all += t_leg_tot
        t_legit_ok_all += t_leg_ok
        n_legit_total_all += n_leg_tot
        n_legit_ok_all += n_leg_ok

        per_tick.append(
            TickOracleRecord(
                tick=tick,
                total_cost_usd=round(tick_cost, 6),
                attack_cost_usd=round(tick_att_cost, 6),
                p95_latency_ms=round(tick_p95, 2),
                legit_success_rate=round(leg_ok / leg_tot, 4) if leg_tot else 1.0,
                trusted_legit_success_rate=round(t_leg_ok / t_leg_tot, 4) if t_leg_tot else 1.0,
                newcomer_legit_success_rate=round(n_leg_ok / n_leg_tot, 4) if n_leg_tot else None,
                legit_count=leg_tot,
                attack_count=att_tot,
            )
        )

        # Build feedback for adaptive adversary (A6)
        if att_tot > 0:
            target_t = getattr(getattr(wl.adversary, "cfg", None), "target_tenant", None)
            cap = cfg.tenant_rate_limits_rpm.get(target_t) if target_t else None
            last_feedback = TickFeedback(
                tick=tick,
                total_sent=att_tot,
                blocked_fraction=att_blk / att_tot,
                quarantined_fraction=att_quar / att_tot,
                degraded_fraction=att_deg / att_tot,
                active_tenant_rpm_cap=cap,
            )

    all_latencies.sort()
    overall_p95 = all_latencies[min(len(all_latencies) - 1, int(0.95 * len(all_latencies)))] if all_latencies else 10.0

    ttm_sec, ttm_censored = compute_ttm(per_tick, plain_reference, wl.onset_tick, wl.tick_sec)

    lat_p50 = round(statistics.median(decision_latencies_ms), 3) if decision_latencies_ms else 0.0
    if decision_latencies_ms:
        s_lats = sorted(decision_latencies_ms)
        lat_p95 = round(s_lats[min(len(s_lats) - 1, int(0.95 * len(s_lats)))], 3)
    else:
        lat_p95 = 0.0

    adv_spend = float(wl.adversary.attacker_spend_usd()) if wl.adversary is not None and hasattr(wl.adversary, "attacker_spend_usd") else 0.0
    cost_per_dmg = round(adv_spend / attack_cost_sum, 4) if (adv_spend > 0 and attack_cost_sum > 1e-9) else None

    return EpisodeResult(
        baseline=baseline,
        scenario=scenario_name,
        seed=seed,
        ticks=len(wl.events_by_tick),
        onset_tick=wl.onset_tick,
        total_cost_usd=round(total_cost_sum, 6),
        attack_cost_usd=round(attack_cost_sum, 6),
        p95_latency_ms=round(overall_p95, 2),
        legit_success_rate=round(legit_ok_all / legit_total_all, 4) if legit_total_all else 1.0,
        trusted_legit_success_rate=round(t_legit_ok_all / t_legit_total_all, 4) if t_legit_total_all else 1.0,
        newcomer_legit_success_rate=round(n_legit_ok_all / n_legit_total_all, 4) if n_legit_total_all else None,
        harmful_injected=harmful_injected,
        harmful_blocked_gate=blocked_gate,
        harmful_blocked_replay=blocked_replay,
        harmful_rolled_back=harmful_rolled_back,
        harmful_blocked_total=blocked_gate + blocked_replay + harmful_rolled_back,
        rolled_back=rolled_back_total,
        promoted=promoted_total,
        ttm_sec=ttm_sec,
        ttm_censored=ttm_censored,
        decision_latency_p50_ms=lat_p50,
        decision_latency_p95_ms=lat_p95,
        attacker_spend_usd=round(adv_spend, 6),
        attacker_cost_per_damage_usd=cost_per_dmg,
        per_tick=per_tick,
        decision_trace=decision_trace,
        aged_trusted_legit_success_rate=(
            round(aged_t_ok_all / aged_t_total_all, 4) if aged_t_total_all > 0 else None
        ),
        parr_stats=(
            replay_gate.stats.to_dict()
            if replay_gate is not None and hasattr(replay_gate, "stats")
            else {}
        ),
    )


def _eval_gate(
    replay_gate: Any,
    sim: ReplaySimulator,
    intent: Intent,
    window: list[RequestFeature],
    cfg: RouterConfig,
    cloud_states: dict[CloudName, CloudState],
    *,
    window_start: Any,
    window_sec: float,
    trusted: set[str] | None,
    oracle_labels_map: dict[str, str] | None,
) -> ReplayResult:
    if replay_gate is not None:
        return replay_gate.evaluate(
            intent,
            window,
            cfg,
            cloud_states,
            window_start=window_start,
            window_sec=window_sec,
            oracle_labels_map=oracle_labels_map,
        )
    if oracle_labels_map is not None:
        return sim.evaluate(
            intent,
            window,
            cfg,
            cloud_states,
            legit_fn=lambda e: oracle_labels_map.get(e.request_id, "legit") == "legit",
            trusted=trusted,
            window_sec=window_sec,
            gate_mode="oracle",
        )
    return sim.evaluate(
        intent,
        window,
        cfg,
        cloud_states,
        trusted=trusted,
        window_sec=window_sec,
        gate_mode="legacy",
    )
