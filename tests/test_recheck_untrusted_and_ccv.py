"""Tests for label-free delta_U newcomer re-check and online CCVStyleGate residual calibration."""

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

from gates import CCVStyleGate
from provenance_ledger import ProvenanceLedger
from replay_simulator import ReplaySimulator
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


def _healthy_states() -> dict[CloudName, CloudState]:
    return {
        CloudName.AWS: CloudState(ts=BASE_EPOCH, cloud=CloudName.AWS, p95_ms=110.0, error_rate=0.0, cold_start_rate=0.02),
        CloudName.GCP: CloudState(ts=BASE_EPOCH, cloud=CloudName.GCP, p95_ms=100.0, error_rate=0.0, cold_start_rate=0.02),
    }


def test_recheck_active_reverts_quarantine_cohort_on_untrusted_newcomer_breach():
    """Label-free re-check must revert quarantine_cohort when untrusted 429 shedding breaches delta_U."""
    ledger = ProvenanceLedger(trust_min_age_sec=86400.0, trust_min_successes=20)
    t_ids = [deterministic_id_hash(f"nc-t-{i}") for i in range(60)]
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
            for h in t_ids
        ],
        baseline_newcomer_counts=[12] * 30,
    )
    sim = ReplaySimulator()
    gate = RobustReplayGate(sim, ledger, ParrConfig(delta_T=0.01, delta_U=0.05, min_trusted=30))
    base_cfg = RouterConfig(quarantine_threshold=0.45, hard_block_threshold=0.15, quarantine_max_concurrency=5)
    states = _healthy_states()

    # Trusted requests are completely unharmed (k_T == 0)
    t_events = [
        RequestFeature(
            request_id=f"u-t-{i}",
            ts=BASE_EPOCH + timedelta(seconds=1),
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=86400.0 * 3,
            payload_size_bucket="small",
            rate_bucket="normal",
            requests_per_min=30.0,
            score=0.90,
            identity_hash=t_ids[i],
        )
        for i in range(60)
    ]
    # Genuine newcomers flooded into capped quarantine_pool -> 429 shedding (k_U > m_bar)
    u_events = [
        RequestFeature(
            request_id=f"u-nc-{j}",
            ts=BASE_EPOCH + timedelta(seconds=1),
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=60.0,
            payload_size_bucket="small",
            rate_bucket="normal",
            requests_per_min=30.0,
            score=0.90,
            identity_hash=deterministic_id_hash(f"u-nc-{j}"),
        )
        for j in range(120)
    ]
    act = ActiveAction(
        intent=Intent(
            agent="ta",
            action=ActionType.QUARANTINE_COHORT.value,
            params={"tenant": "tenant-public", "cohort": "untrusted"},
            ttl_seconds=120,
        ),
        promoted_at=BASE_EPOCH,
    )
    surviving, cfg_after, events = gate.recheck_active(
        [act],
        base_cfg,
        t_events + u_events,
        states,
        now=BASE_EPOCH + timedelta(seconds=10),
        window_start=BASE_EPOCH,
        window_sec=10.0,
    )
    # min(12, k_U) / (60 + 12) = 12/72 = 0.1667 > 0.05 (delta_U) -> must revert!
    assert surviving == []
    assert cfg_after.cohort_rules == []
    assert any(e["stage"] == "reverted" and "untrusted_total_bound_breached" in e["outcome"] for e in events)


def test_ccv_style_gate_calibrates_residuals_online():
    """CCVStyleGate must start with empty residuals (q_hat=0) and update from real replay-vs-canary errors."""
    sim = ReplaySimulator()
    ccv = CCVStyleGate(sim, alpha=0.10)
    assert ccv.q_hat == 0.0
    for _ in range(10):
        ccv.update_residual(predicted_delta=0.0, observed_delta=-0.04)
    assert ccv.q_hat >= 0.039
