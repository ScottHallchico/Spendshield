"""Regression tests for PARR re-validation, RQ2 scenarios, active ablations, and m_bar estimation."""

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

from baselines import run_baseline_episode
from provenance_ledger import ProvenanceLedger
from replay_simulator import ReplaySimulator
from replay_simulator.calibration import OnlineRiskCalibrator
from replay_simulator.robust import ParrConfig, RobustReplayGate
from scenarios import BASE_EPOCH, IdentityHistory, deterministic_id_hash, generate_timeline
from spendshield_core.schemas import (
    ActionType,
    CloudName,
    CloudState,
    Intent,
    RequestFeature,
    RouterConfig,
)


def _healthy_states() -> dict[CloudName, CloudState]:
    return {
        CloudName.AWS: CloudState(ts=BASE_EPOCH, cloud=CloudName.AWS, p95_ms=110.0, error_rate=0.0, cold_start_rate=0.02),
        CloudName.GCP: CloudState(ts=BASE_EPOCH, cloud=CloudName.GCP, p95_ms=100.0, error_rate=0.0, cold_start_rate=0.02),
    }


def _make_ledger(n_trusted: int = 40) -> tuple[ProvenanceLedger, list[str]]:
    ledger = ProvenanceLedger(trust_min_age_sec=86400.0, trust_min_successes=20)
    ids = [deterministic_id_hash(f"fix-t-{i}") for i in range(n_trusted)]
    ledger.seed_history(
        [
            IdentityHistory(
                identity_hash=h,
                tenant="tenant-public",
                first_seen=BASE_EPOCH - timedelta(days=5),
                last_seen=BASE_EPOCH - timedelta(minutes=1),
                request_count=100,
                success_count=100,
                qualified_at=BASE_EPOCH - timedelta(days=4),
            )
            for h in ids
        ],
        baseline_newcomer_counts=[12] * 30,
    )
    return ledger, ids


def test_parr_rechecks_and_reverts_promoted_throttle_on_flash_crowd():
    """Problem 1: trusted success on flash_plus_stealth improves sharply and recheck_active reverts harmful throttle."""
    from replay_simulator.robust import ActiveAction

    # End-to-end episode check (was 0.7676 trusted / 0.3936 newcomer before fixes)
    ep = run_baseline_episode("parr", "flash_plus_stealth", 1000)
    assert ep.trusted_legit_success_rate > 0.90

    # Direct re-check verification: promoted throttle_tenant(max_rpm=60) on calm traffic must revert during flash crowd
    ledger, t_ids = _make_ledger(40)
    sim = ReplaySimulator()
    gate = RobustReplayGate(sim, ledger, ParrConfig(delta_T=0.01, delta_U=0.05, min_trusted=30))
    base_cfg = RouterConfig()
    states = _healthy_states()
    intent = Intent(
        agent="ta",
        action=ActionType.THROTTLE_TENANT.value,
        params={"tenant": "tenant-public", "max_rpm": 60},
        ttl_seconds=120,
    )
    active = [ActiveAction(intent=intent, promoted_at=BASE_EPOCH)]

    # Calm traffic (rpm=30): stays active
    calm_events = [
        RequestFeature(
            request_id=f"rc-calm-{i}",
            ts=BASE_EPOCH + timedelta(seconds=10),
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=86400.0,
            payload_size_bucket="small",
            rate_bucket="normal",
            requests_per_min=30.0,
            score=0.9,
            identity_hash=t_ids[i % len(t_ids)],
        )
        for i in range(40)
    ]
    surviving, cfg_calm, evs_calm = gate.recheck_active(
        active, base_cfg, calm_events, states, now=BASE_EPOCH + timedelta(seconds=20), window_start=BASE_EPOCH
    )
    assert len(surviving) == 1
    assert cfg_calm.tenant_rate_limits_rpm.get("tenant-public") == 60
    assert evs_calm == []

    # Flash crowd (rpm=90 for half of trusted cohort): breaches delta_T=0.01 and MUST revert
    flash_events = [
        RequestFeature(
            request_id=f"rc-flash-{i}",
            ts=BASE_EPOCH + timedelta(seconds=30),
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=86400.0,
            payload_size_bucket="small",
            rate_bucket="elevated",
            requests_per_min=90.0 if i < 20 else 30.0,
            score=0.9,
            identity_hash=t_ids[i % len(t_ids)],
        )
        for i in range(40)
    ]
    surviving2, cfg_flash, evs_flash = gate.recheck_active(
        surviving, base_cfg, flash_events, states, now=BASE_EPOCH + timedelta(seconds=30), window_start=BASE_EPOCH
    )
    assert surviving2 == []
    assert "tenant-public" not in cfg_flash.tenant_rate_limits_rpm
    assert any(e["stage"] == "reverted" and "bound_breached" in e["outcome"] for e in evs_flash)


def test_parr_expires_promoted_action_after_ttl():
    """Problem 1: active promoted action must expire once intent.ttl_seconds elapses."""
    from replay_simulator.robust import ActiveAction

    ledger, t_ids = _make_ledger(35)
    sim = ReplaySimulator()
    gate = RobustReplayGate(sim, ledger, ParrConfig(delta_T=0.01, delta_U=0.05, min_trusted=30))
    base_cfg = RouterConfig()
    states = _healthy_states()
    t_events = [
        RequestFeature(
            request_id=f"ttl-{i}",
            ts=BASE_EPOCH + timedelta(seconds=150),
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=86400.0,
            payload_size_bucket="small",
            rate_bucket="normal",
            requests_per_min=30.0,
            score=0.9,
            identity_hash=t_ids[i % len(t_ids)],
        )
        for i in range(35)
    ]
    intent = Intent(
        agent="ta",
        action=ActionType.THROTTLE_TENANT.value,
        params={"tenant": "tenant-public", "max_rpm": 60},
        ttl_seconds=120,
    )
    active = [ActiveAction(intent=intent, promoted_at=BASE_EPOCH)]
    remaining, cfg_after, events = gate.recheck_active(
        active,
        base_cfg,
        t_events,
        states,
        now=BASE_EPOCH + timedelta(seconds=150),
        window_start=BASE_EPOCH + timedelta(seconds=90),
    )
    assert remaining == []
    assert "tenant-public" not in cfg_after.tenant_rate_limits_rpm
    assert any(e["stage"] == "expired" for e in events)


def test_ablation_downgrade_has_effect():
    """Problem 3: allow_downgrade=True vs False must diverge when trusted_ok and !untrusted_ok."""
    ledger, t_ids = _make_ledger(40)
    sim = ReplaySimulator()
    cfg = RouterConfig()
    states = _healthy_states()
    t_events = [
        RequestFeature(
            request_id=f"dg-t-{i}",
            ts=BASE_EPOCH,
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=86400.0 * 3,
            payload_size_bucket="small",
            rate_bucket="normal",
            requests_per_min=30.0,
            score=0.9,
            identity_hash=t_ids[i % len(t_ids)],
        )
        for i in range(100)
    ]
    u_events = [
        RequestFeature(
            request_id=f"dg-u-{j}",
            # Spread across the 60s window so untrusted quarantine rate matches window_sec=60.0
            ts=BASE_EPOCH + timedelta(seconds=j % 60),
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=86400.0 * 3,
            payload_size_bucket="small",
            rate_bucket="elevated",
            requests_per_min=75.0,
            score=0.9,
            identity_hash=deterministic_id_hash(f"dg-u-{j}"),
        )
        for j in range(50)
    ]
    window = t_events + u_events
    intent = Intent(agent="ta", action=ActionType.THROTTLE_TENANT.value, params={"tenant": "tenant-public", "max_rpm": 60})

    # m_bar=12 -> u_bnd = 12 / (100 + 12) = 0.107 > delta_U (0.05) while k_T=0
    g_on = RobustReplayGate(sim, ledger, ParrConfig(delta_T=0.01, delta_U=0.05, min_trusted=30, allow_downgrade=True))
    g_off = RobustReplayGate(sim, ledger, ParrConfig(delta_T=0.01, delta_U=0.05, min_trusted=30, allow_downgrade=False))

    r_on = g_on.evaluate(intent, window, cfg, states, window_start=BASE_EPOCH)
    r_off = g_off.evaluate(intent, window, cfg, states, window_start=BASE_EPOCH)

    assert r_on.passed is True and r_on.robust is not None and r_on.robust.downgraded is True
    assert r_off.passed is False and r_off.robust is not None and r_off.robust.downgraded is False
    assert r_on.final_params != r_off.final_params


def test_ablation_online_calibration_has_effect():
    """Problem 3: OnlineRiskCalibrator tightening delta_U under canary drift must change gate decision."""
    ledger, t_ids = _make_ledger(40)
    sim = ReplaySimulator()
    cfg = RouterConfig()
    states = _healthy_states()
    # n_T=250, m_bar=12 -> u_bnd = 12 / 262 = 0.0458 (passes delta_U=0.05, fails once tightened below 0.0458)
    t_events = [
        RequestFeature(
            request_id=f"cal-t-{i}",
            ts=BASE_EPOCH,
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=86400.0 * 3,
            payload_size_bucket="small",
            rate_bucket="normal",
            requests_per_min=30.0,
            score=0.9,
            identity_hash=t_ids[i % len(t_ids)],
        )
        for i in range(250)
    ]
    u_events = [
        RequestFeature(
            request_id=f"cal-u-{j}",
            ts=BASE_EPOCH,
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=86400.0 * 3,
            payload_size_bucket="small",
            rate_bucket="elevated",
            requests_per_min=75.0,
            score=0.9,
            identity_hash=deterministic_id_hash(f"cal-u-{j}"),
        )
        for j in range(40)
    ]
    window = t_events + u_events
    intent = Intent(agent="ta", action=ActionType.THROTTLE_TENANT.value, params={"tenant": "tenant-public", "max_rpm": 60})

    cal = OnlineRiskCalibrator(delta_T=0.01, delta_U_init=0.05, target_miscoverage=0.10, step=0.01)
    # Single miscovered canary observation tightens delta_U from 0.05 -> 0.041 (< 0.0458)
    cal.update(trusted_success_control=0.99, trusted_success_canary=0.95)
    assert cal.delta_U < 0.0458

    g_cal = RobustReplayGate(sim, ledger, ParrConfig(delta_T=0.01, delta_U=0.05, allow_downgrade=False), calibrator=cal)
    g_nocal = RobustReplayGate(sim, ledger, ParrConfig(delta_T=0.01, delta_U=0.05, allow_downgrade=False), calibrator=None)

    r_cal = g_cal.evaluate(intent, window, cfg, states, window_start=BASE_EPOCH)
    r_nocal = g_nocal.evaluate(intent, window, cfg, states, window_start=BASE_EPOCH)

    assert r_nocal.passed is True
    assert r_cal.passed is False


def test_ablation_trust_age_has_effect_on_synthetic_prehistory():
    """Problem 3: synthetic prehistory ages must span 1h, 6h, 24h, and 72h buckets."""
    wl = generate_timeline("flash_crowd_newcomers", seed=3000, ticks=24)
    sizes = []
    for age_sec in (3600.0, 21600.0, 86400.0, 259200.0):
        ledger = ProvenanceLedger(trust_min_age_sec=age_sec, trust_min_successes=20)
        ledger.seed_history(wl.prehistory, baseline_newcomer_counts=wl.baseline_newcomer_counts)
        sizes.append(len(ledger.trusted_set(wl.base_epoch)))
    assert sizes[0] > sizes[1] > sizes[2] > sizes[3], f"Expected strictly decreasing trusted sets, got {sizes}"


def test_mbar_tracks_newcomer_request_volume_from_earlier_clean_windows():
    """Problem 4: m_bar must track newcomer request volume (not unique IDs) strictly from clean windows."""
    t0 = BASE_EPOCH
    ledger = ProvenanceLedger(trust_min_age_sec=86400.0, trust_min_successes=20, window_sec=60.0)
    # 24 earlier clean windows where a single newcomer sends 3 requests each
    for w in range(24):
        ws = t0 + timedelta(seconds=w * 60)
        evs = [
            RequestFeature(
                request_id=f"nc-{w}-{r}",
                ts=ws + timedelta(seconds=r * 5),
                tenant="tenant-public",
                endpoint="/api/compute",
                token_age_sec=10.0,
                payload_size_bucket="small",
                rate_bucket="normal",
                requests_per_min=10.0,
                identity_hash=deterministic_id_hash(f"nc-id-{w}"),
            )
            for r in range(3)
        ]
        ledger.observe(evs)
        ledger.mark_window(ws, attack_suspected=False)
    # Suspected attack window with 100 newcomer requests must be excluded
    ws_att = t0 + timedelta(seconds=24 * 60)
    ledger.observe(
        [
            RequestFeature(
                request_id=f"att-{r}",
                ts=ws_att + timedelta(milliseconds=r * 100),
                tenant="tenant-public",
                endpoint="/api/compute",
                token_age_sec=10.0,
                payload_size_bucket="small",
                rate_bucket="normal",
                requests_per_min=10.0,
                identity_hash=deterministic_id_hash(f"att-id-{r}"),
            )
            for r in range(100)
        ]
    )
    ledger.mark_window(ws_att, attack_suspected=True)

    m_bar = ledger.newcomer_quantile(q=0.99, min_windows=24, default=20.0)
    assert m_bar == 3.0, f"Expected newcomer request volume m_bar=3.0, got {m_bar}"
