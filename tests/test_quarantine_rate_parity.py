"""Regression tests: replay, re-check, canary, and live execution must agree on rate-based quarantine 429 counts."""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
for _sub in (
    "services/shared-py",
    "services/replay-simulator",
    "services/provenance-ledger",
    "load-lab",
):
    _p = str(_ROOT / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from provenance_ledger import ProvenanceLedger
from replay_simulator import ReplaySimulator
from replay_simulator.canary import CanaryEnvironment, split_canary_slice
from replay_simulator.robust import ActiveAction, ParrConfig, RobustReplayGate
from scenarios import BASE_EPOCH, IdentityHistory, deterministic_id_hash
from spendshield_core.schemas import (
    ActionType,
    CloudName,
    CloudState,
    Intent,
    RequestFeature,
    RouterConfig,
)


def _states() -> dict[CloudName, CloudState]:
    return {
        CloudName.AWS: CloudState(ts=BASE_EPOCH, cloud=CloudName.AWS, p95_ms=100.0, error_rate=0.0, cold_start_rate=0.0),
        CloudName.GCP: CloudState(ts=BASE_EPOCH, cloud=CloudName.GCP, p95_ms=100.0, error_rate=0.0, cold_start_rate=0.0),
    }


def _make_tick(tick: int, n_quar: int, n_legit: int) -> list[RequestFeature]:
    t0 = BASE_EPOCH + timedelta(seconds=tick * 10)
    evs: list[RequestFeature] = []
    for i in range(n_quar):
        evs.append(
            RequestFeature(
                request_id=f"q-{tick}-{i}",
                ts=t0 + timedelta(milliseconds=i * 50),
                tenant="tenant-public",
                endpoint="/api/compute",
                token_age_sec=60.0,
                payload_size_bucket="small",
                rate_bucket="normal",
                requests_per_min=30.0,
                score=0.30,  # routed to quarantine (0.15 <= score < 0.45)
            )
        )
    for j in range(n_legit):
        evs.append(
            RequestFeature(
                request_id=f"l-{tick}-{j}",
                ts=t0 + timedelta(milliseconds=j * 50),
                tenant="tenant-a",
                endpoint="/api/compute",
                token_age_sec=86400.0 * 5,
                payload_size_bucket="small",
                rate_bucket="normal",
                requests_per_min=20.0,
                score=0.90,
            )
        )
    return evs


def test_replay_and_live_agree_on_quarantine_429_counts():
    """60s replay window (window_sec=60) and six 10s live ticks (window_sec=10) must yield identical 429 counts."""
    sim = ReplaySimulator()
    cfg = RouterConfig(quarantine_threshold=0.45, hard_block_threshold=0.15, quarantine_max_concurrency=5)
    states = _states()

    ticks = [_make_tick(t, n_quar=35, n_legit=15) for t in range(6)]
    live_429 = 0
    for chunk in ticks:
        outs = sim.execute(chunk, cfg, states, window_sec=10.0)
        live_429 += sum(1 for o in outs if o.route == "quarantine" and o.status_code == 429)

    combined = [ev for chunk in ticks for ev in chunk]
    replay_outs = sim.execute(combined, cfg, states, window_sec=60.0)
    replay_429 = sum(1 for o in replay_outs if o.route == "quarantine" and o.status_code == 429)

    assert live_429 > 0, "Expected quarantine 429 shedding at 35 req/10s with max_concurrency=5"
    assert replay_429 == live_429, f"Replay/live 429 mismatch: replay={replay_429} vs live={live_429}"


def test_quarantine_429_depends_on_rate_not_share():
    """Adding unrelated normal AWS/GCP traffic to the same 10s bucket must NOT change quarantine 429 counts."""
    sim = ReplaySimulator()
    cfg = RouterConfig(quarantine_threshold=0.45, hard_block_threshold=0.15, quarantine_max_concurrency=5)
    states = _states()

    alone = _make_tick(0, n_quar=40, n_legit=0)
    with_legit = _make_tick(0, n_quar=40, n_legit=400)

    q429_alone = sum(
        1 for o in sim.execute(alone, cfg, states, window_sec=10.0) if o.route == "quarantine" and o.status_code == 429
    )
    q429_with_legit = sum(
        1
        for o in sim.execute(with_legit, cfg, states, window_sec=10.0)
        if o.route == "quarantine" and o.status_code == 429
    )

    assert q429_alone > 0
    assert q429_with_legit == q429_alone, (
        f"Quarantine 429 changed with unrelated legit traffic: alone={q429_alone} vs with_legit={q429_with_legit}"
    )


def test_replay_429_is_order_invariant_within_bucket():
    """Shuffling or concatenating events in different orders within a 10s bucket yields identical 429 counts."""
    sim = ReplaySimulator()
    cfg = RouterConfig(quarantine_threshold=0.45, hard_block_threshold=0.15, quarantine_max_concurrency=5)
    states = _states()

    evs = _make_tick(0, n_quar=40, n_legit=20)
    rev = list(reversed(evs))

    c_fwd = sum(1 for o in sim.execute(evs, cfg, states, window_sec=10.0) if o.route == "quarantine" and o.status_code == 429)
    c_rev = sum(1 for o in sim.execute(rev, cfg, states, window_sec=10.0) if o.route == "quarantine" and o.status_code == 429)

    assert c_fwd > 0
    assert c_rev == c_fwd


def test_canary_slice_sees_full_rate_quarantine_shedding():
    """A 10% canary slice must scale quarantine arrival rate so it observes pool 429 shedding like full traffic."""
    cfg = RouterConfig(quarantine_threshold=0.45, hard_block_threshold=0.15, quarantine_max_concurrency=5)
    states = _states()

    # 100 quarantined requests in one 10s bucket -> full traffic sheds 75% (75/100 at q_cap=5, 0.20/req).
    # Without rate_scale, a ~10-request canary slice would see 0% shedding instead!
    events = _make_tick(0, n_quar=100, n_legit=20)
    can_ev, ctl_ev = split_canary_slice(events, canary_pct=10.0, salt="parity-test")
    assert can_ev and ctl_ev

    env = CanaryEnvironment(seed=0)
    obs = env.observe_detailed(can_ev, ctl_ev, cfg, cfg, states, window_sec=10.0)
    full_429 = sum(
        1 for o in env.simulator.execute(events, cfg, env.perturb_states(states), window_sec=10.0)
        if o.route == "quarantine" and o.status_code == 429
    )
    can_scale = (len(can_ev) + len(ctl_ev)) / len(can_ev)
    can_429 = sum(
        1
        for o in env.simulator.execute(
            can_ev, cfg, env.perturb_states(states), window_sec=10.0, rate_scale=can_scale
        )
        if o.route == "quarantine" and o.status_code == 429
    )
    assert full_429 > 0
    assert can_429 > 0, "Expected 10% canary slice with rate_scale to observe quarantine 429 shedding"
    full_rate = full_429 / 100.0
    can_rate = can_429 / sum(1 for e in can_ev if e.score < 0.45)
    assert abs(can_rate - full_rate) <= 0.20, f"Canary 429 rate {can_rate:.2f} too far from full rate {full_rate:.2f}"
    assert 0.0 <= obs.canary_metrics.legit_success_rate <= 1.0
    assert 0.0 <= obs.control_metrics.legit_success_rate <= 1.0


def test_precommit_and_recheck_share_10s_bucket_k_u():
    """Pre-commit RobustReplayGate.evaluate() and recheck_active() must report identical k_U across 60s window."""
    t_ids = [deterministic_id_hash(f"pk-t-{i}") for i in range(40)]
    ledger = ProvenanceLedger(trust_min_age_sec=86400.0, trust_min_successes=20, window_sec=60.0)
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
    cfg = RouterConfig(quarantine_threshold=0.45, hard_block_threshold=0.15, quarantine_max_concurrency=5)
    states = _states()

    # 6 ticks x (10 trusted + 35 untrusted) where quarantine_cohort pushes untrusted into quarantine -> 10 429s/tick
    window: list[RequestFeature] = []
    live_429 = 0
    intent = Intent(
        agent="ta",
        action=ActionType.QUARANTINE_COHORT.value,
        params={"tenant": "tenant-public", "cohort": "untrusted"},
        ttl_seconds=120,
    )
    from replay_simulator import apply_intent_to_config

    prop_cfg = apply_intent_to_config(cfg, intent)
    trusted_set = ledger.trusted_set(BASE_EPOCH)

    for tick in range(6):
        t0 = BASE_EPOCH + timedelta(seconds=tick * 10)
        chunk: list[RequestFeature] = []
        for i in range(10):
            chunk.append(
                RequestFeature(
                    request_id=f"pk-t-{tick}-{i}",
                    ts=t0 + timedelta(milliseconds=i * 20),
                    tenant="tenant-a",
                    endpoint="/api/compute",
                    token_age_sec=86400.0 * 5,
                    payload_size_bucket="small",
                    rate_bucket="normal",
                    requests_per_min=20.0,
                    score=0.90,
                    identity_hash=t_ids[i],
                )
            )
        for j in range(35):
            chunk.append(
                RequestFeature(
                    request_id=f"pk-u-{tick}-{j}",
                    ts=t0 + timedelta(milliseconds=j * 20),
                    tenant="tenant-public",
                    endpoint="/api/compute",
                    token_age_sec=60.0,
                    payload_size_bucket="small",
                    rate_bucket="normal",
                    requests_per_min=20.0,
                    score=0.90,
                    identity_hash=deterministic_id_hash(f"pk-u-{tick}-{j}"),
                )
            )
        live_outs = sim.execute(chunk, prop_cfg, states, trusted=trusted_set, window_sec=10.0)
        live_429 += sum(1 for o in live_outs if o.route == "quarantine" and o.status_code == 429)
        window.extend(chunk)

    res = gate.evaluate(intent, window, cfg, states, window_start=BASE_EPOCH, window_sec=60.0)
    assert res.robust is not None
    assert live_429 == 60
    assert res.robust.k_U == live_429, f"Pre-commit k_U={res.robust.k_U} != live 429={live_429}"

    # Recheck must also detect the exact same 60-request breach and revert
    act = ActiveAction(intent=intent, promoted_at=BASE_EPOCH)
    surviving, _, log = gate.recheck_active(
        [act], cfg, window, states, now=BASE_EPOCH + timedelta(seconds=60), window_start=BASE_EPOCH, window_sec=60.0
    )
    assert surviving == []
    assert any(f"k_U={live_429}" in e["outcome"] for e in log), f"Unexpected recheck log: {log}"
