"""Tests enforcing fair gate-based baseline setup, total-harm recheck, bound stats, and episode-level downgrade."""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
for _sub in (
    "experiments",
    "experiments/research",
    "load-lab",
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
):
    _p = str(_ROOT / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from ablations import run_ablation_task
from adversaries import AdversaryConfig, Knowledge, make_adversary
from baselines import GATE_BASELINES, _make_ledger, run_baseline_episode
from provenance_ledger import ProvenanceLedger
from replay_simulator import ReplaySimulator
from replay_simulator.robust import ActiveAction, ParrConfig, RobustReplayGate
from scenarios import BASE_EPOCH, IdentityHistory, deterministic_id_hash, generate_timeline
from spendshield_core.policy import load_policy
from spendshield_core.schemas import (
    ActionType,
    CloudName,
    CloudState,
    Intent,
    RequestFeature,
    RouterConfig,
)
from workloads import load_workload_arrival


def _healthy_states() -> dict[CloudName, CloudState]:
    return {
        CloudName.AWS: CloudState(ts=BASE_EPOCH, cloud=CloudName.AWS, p95_ms=110.0, error_rate=0.0, cold_start_rate=0.02),
        CloudName.GCP: CloudState(ts=BASE_EPOCH, cloud=CloudName.GCP, p95_ms=100.0, error_rate=0.0, cold_start_rate=0.02),
    }


def test_all_gate_baselines_share_ledger_and_initial_candidates(monkeypatch):
    """Requirement 1: replay_gate, ccv_conformal, oracle_label_gate, and parr get the exact same ledger and proposals."""
    import baselines as bl_mod

    observed: dict[str, dict] = {}
    orig_run_episode = bl_mod.run_episode

    def _spy(scenario_name, baseline, seed, **kwargs):
        wl = generate_timeline(scenario_name, seed=seed, ticks=12)
        pol = kwargs.get("policy") or load_policy()
        lf = kwargs.get("ledger_factory")
        assert lf is not None, f"Baseline {baseline} is missing ledger_factory!"
        ledger = lf(wl, pol)
        observed[baseline] = {
            "trust_min_age_sec": ledger.trust_min_age_sec,
            "trust_min_successes": ledger.trust_min_successes,
            "trusted_set": frozenset(ledger.trusted_set(wl.base_epoch)),
        }
        return orig_run_episode(scenario_name, baseline, seed, **kwargs)

    monkeypatch.setattr(bl_mod, "run_episode", _spy)

    first_actions: dict[str, tuple] = {}
    for b in GATE_BASELINES:
        adv = make_adversary(AdversaryConfig(kind="A3", attack_fraction=0.45, knowledge=Knowledge.FEATURES, seed=3000))
        ep = run_baseline_episode(b, "flash_crowd_newcomers", 3000, ticks=12, adversary=adv)
        assert ep.decision_trace, f"Expected non-empty decision_trace for {b}"
        first = ep.decision_trace[0]
        first_actions[b] = (first["tick"], first["action"], tuple(sorted(first["params"].items())))

    ref = observed["parr"]
    for b in GATE_BASELINES:
        assert observed[b] == ref, f"Ledger mismatch for {b}: {observed[b]} vs {ref}"
        assert first_actions[b] == first_actions["parr"], (
            f"Candidate mismatch for {b}: {first_actions[b]} vs {first_actions['parr']}"
        )


def test_recheck_active_measures_total_harm_including_quarantine_shedding():
    """Requirement 4: recheck_active must run full window so untrusted quarantine overflow 429s count as trusted harm."""
    ledger = ProvenanceLedger(trust_min_age_sec=86400.0, trust_min_successes=20)
    t_ids = [deterministic_id_hash(f"tot-t-{i}") for i in range(40)]
    ledger.seed_history(
        [
            IdentityHistory(
                identity_hash=h,
                tenant="tenant-a",
                first_seen=BASE_EPOCH - timedelta(days=5),
                last_seen=BASE_EPOCH - timedelta(minutes=1),
                request_count=100,
                success_count=100,
                qualified_at=BASE_EPOCH - timedelta(days=4),
            )
            for h in t_ids
        ],
        baseline_newcomer_counts=[10] * 30,
    )
    sim = ReplaySimulator()
    gate = RobustReplayGate(sim, ledger, ParrConfig(delta_T=0.01, delta_U=0.05, min_trusted=30))
    base_cfg = RouterConfig(quarantine_threshold=0.45, hard_block_threshold=0.15, quarantine_max_concurrency=1)
    states = _healthy_states()

    # Trusted requests with borderline score 0.50 (safe under base_cfg 0.45, quarantined under raised 0.60!)
    t_events = [
        RequestFeature(
            request_id=f"tot-t-{i}",
            ts=BASE_EPOCH + timedelta(seconds=1),
            tenant="tenant-a",
            endpoint="/api/compute",
            token_age_sec=86400.0 * 3,
            payload_size_bucket="small",
            rate_bucket="normal",
            requests_per_min=30.0,
            score=0.50,
            identity_hash=t_ids[i],
        )
        for i in range(40)
    ]
    # Massive untrusted flood filling the quarantine pool (score 0.30 -> quarantined under BOTH configs)
    u_events = [
        RequestFeature(
            request_id=f"tot-u-{j}",
            ts=BASE_EPOCH + timedelta(seconds=1),
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=100.0,
            payload_size_bucket="small",
            rate_bucket="normal",
            requests_per_min=30.0,
            score=0.30,
            identity_hash=deterministic_id_hash(f"tot-u-{j}"),
        )
        for j in range(120)
    ]
    window = t_events + u_events

    # Raising quarantine_threshold to 0.60 pushes trusted (score=0.50) into the flooded quarantine pool -> 429 shedding!
    act = ActiveAction(
        intent=Intent(
            agent="ta",
            action=ActionType.SET_QUARANTINE_THRESHOLD.value,
            params={"threshold": 0.60},
            ttl_seconds=120,
        ),
        promoted_at=BASE_EPOCH,
    )
    surviving, cfg_after, events = gate.recheck_active(
        [act],
        base_cfg,
        window,
        states,
        now=BASE_EPOCH + timedelta(seconds=10),
        window_start=BASE_EPOCH,
        window_sec=10.0,
    )
    assert surviving == [], "Expected quarantine-overflow action to be reverted on total-harm recheck"
    assert cfg_after.quarantine_threshold == 0.45
    assert any(e["stage"] == "reverted" and "trusted_total_bound_breached" in e["outcome"] for e in events)


def test_parr_stats_log_rejections_and_downgrade_fires_in_episode():
    """Requirements 3 & 5: verify PARR bound rejection counters and episode-level downgrade firing."""
    arr, _ = load_workload_arrival(None, seed=42, ticks=24)
    res_on = run_ablation_task(("downgrade_stress_on", 3000, 24, arr))
    res_off = run_ablation_task(("downgrade_stress_off", 3000, 24, arr))

    assert res_on["downgraded"] > 0, f"Expected downgrade to fire on downgrade_scenario, got {res_on}"
    assert res_off["rejected_untrusted"] > 0, f"Expected untrusted bound rejection without downgrade, got {res_off}"
    assert res_on["downgraded"] != res_off["downgraded"]
