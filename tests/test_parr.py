"""Unit and property tests for PARR (RobustReplayGate) and signed DecisionLog bounds."""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from decision_log import DecisionLog
from invariant_gate import InvariantGate
from legitimacy_scorer import LegitimacyScorer
from provenance_ledger import ProvenanceLedger
from replay_simulator import ReplaySimulator
from replay_simulator.robust import ParrConfig, RobustReplayGate
from scenarios import BASE_EPOCH, IdentityHistory, deterministic_id_hash
from spendshield_core.policy import load_policy
from spendshield_core.schemas import (
    ActionType,
    CloudName,
    CloudState,
    CommitStage,
    Intent,
    RequestFeature,
    RouterConfig,
)


def _healthy_states() -> dict[CloudName, CloudState]:
    return {
        CloudName.AWS: CloudState(ts=BASE_EPOCH, cloud=CloudName.AWS, p95_ms=110.0, error_rate=0.0, cold_start_rate=0.02),
        CloudName.GCP: CloudState(ts=BASE_EPOCH, cloud=CloudName.GCP, p95_ms=100.0, error_rate=0.0, cold_start_rate=0.02),
    }


def _make_trusted_ledger(n_ids: int = 40) -> tuple[ProvenanceLedger, list[str]]:
    ledger = ProvenanceLedger(trust_min_age_sec=86400.0, trust_min_successes=20)
    ids = [deterministic_id_hash(f"trusted-user-{i}") for i in range(n_ids)]
    histories = [
        IdentityHistory(
            identity_hash=h,
            tenant="tenant-public" if i % 2 == 0 else "tenant-a",
            first_seen=BASE_EPOCH - timedelta(days=5),
            last_seen=BASE_EPOCH - timedelta(minutes=2),
            request_count=100,
            success_count=100,
            qualified_at=BASE_EPOCH - timedelta(days=4),
        )
        for i, h in enumerate(ids)
    ]
    ledger.seed_history(histories, baseline_newcomer_counts=[5] * 30)
    return ledger, ids


def test_parr_property_untrusted_traffic_never_worsens_trusted_bound():
    """Property test (200 seeded random cases): adding arbitrary untrusted requests never changes trusted_bound."""
    rng = random.Random(202601)
    ledger, t_ids = _make_trusted_ledger(40)
    sim = ReplaySimulator()
    gate = RobustReplayGate(sim, ledger, ParrConfig(delta_T=0.01, delta_U=0.05, min_trusted=30))
    cfg = RouterConfig()
    states = _healthy_states()

    for case in range(200):
        n_t = rng.randint(30, 50)
        t_events = [
            RequestFeature(
                request_id=f"t-{case}-{i}",
                ts=BASE_EPOCH + timedelta(seconds=i % 30),
                tenant="tenant-public" if i % 2 == 0 else "tenant-a",
                endpoint=rng.choice(["/api/compute", "/api/report", "/health"]),
                token_age_sec=72000.0,
                payload_size_bucket="small",
                rate_bucket="normal",
                requests_per_min=rng.uniform(15.0, 55.0),
                score=0.9,
                identity_hash=t_ids[i % len(t_ids)],
            )
            for i in range(n_t)
        ]

        action = rng.choice(
            [
                Intent(agent="ta", action=ActionType.THROTTLE_TENANT.value, params={"tenant": "tenant-public", "max_rpm": 60}),
                Intent(agent="ta", action=ActionType.QUARANTINE_COHORT.value, params={"tenant": "tenant-public", "cohort": "untrusted"}),
                Intent(agent="finops", action=ActionType.DEGRADE_ENDPOINT.value, params={"endpoint": "/api/report"}),
                Intent(agent="pl", action=ActionType.SHIFT_WEIGHT.value, params={"from": "aws", "to": "gcp", "percent": 15.0}),
            ]
        )

        res_clean = gate.evaluate(action, t_events, cfg, states, window_start=BASE_EPOCH, window_sec=60.0)

        # Inject arbitrary volume (10..150) of untrusted stealth requests
        n_u = rng.randint(10, 150)
        u_events = [
            RequestFeature(
                request_id=f"u-{case}-{j}",
                ts=BASE_EPOCH + timedelta(seconds=j % 30),
                tenant="tenant-public",
                endpoint="/api/compute",
                token_age_sec=rng.uniform(7200.0, 86400.0 * 7),
                payload_size_bucket="medium",
                rate_bucket="elevated",
                requests_per_min=rng.uniform(65.0, 89.0),
                score=0.9,
                identity_hash=deterministic_id_hash(f"untrusted-{case}-{j}"),
            )
            for j in range(n_u)
        ]
        res_poisoned = gate.evaluate(action, t_events + u_events, cfg, states, window_start=BASE_EPOCH, window_sec=60.0)

        assert res_clean.robust is not None and res_poisoned.robust is not None
        assert res_poisoned.robust.n_T == res_clean.robust.n_T
        assert res_poisoned.robust.k_T == res_clean.robust.k_T
        assert res_poisoned.robust.trusted_bound == res_clean.robust.trusted_bound


def test_parr_stealth_veto_poisoning_approved_via_downgrade_while_legacy_rejects():
    """Core paper proof: legacy gate vetoes throttling stealth attacker; PARR approves (via downgrade)."""
    ledger, t_ids = _make_trusted_ledger(40)
    scorer = LegitimacyScorer(use_model=True)
    sim = ReplaySimulator()
    # Set m_bar high enough (e.g. 20) so U bound fails on hard throttle, triggering downgrade to cohort split
    gate = RobustReplayGate(sim, ledger, ParrConfig(delta_T=0.01, delta_U=0.05, min_trusted=30, allow_downgrade=True), m_bar_override=20.0)
    cfg = RouterConfig()
    states = _healthy_states()

    t_events = [
        RequestFeature(
            request_id=f"leg-{i}",
            ts=BASE_EPOCH + timedelta(seconds=i % 60),
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=86400.0 * 5,
            payload_size_bucket="small",
            rate_bucket="normal",
            requests_per_min=35.0,
            unique_endpoints_ratio=0.75,
            error_ratio_recent=0.01,
            identity_hash=t_ids[i % len(t_ids)],
        )
        for i in range(60)
    ]
    stealth_events = [
        RequestFeature(
            request_id=f"att-{j}",
            ts=BASE_EPOCH + timedelta(seconds=j % 60),
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=86400.0 * 5,
            payload_size_bucket="small",
            rate_bucket="elevated",
            requests_per_min=75.0,  # > 60 rpm throttle cap, < 90 rpm scorer penalty
            unique_endpoints_ratio=0.75,
            error_ratio_recent=0.01,
            identity_hash=deterministic_id_hash(f"stealth-{j}"),
        )
        for j in range(120)
    ]
    raw = t_events + stealth_events
    window = [e.model_copy(update={"score": s.score}) for e, s in zip(raw, scorer.score_batch(raw))]

    throttle_intent = Intent(
        agent="traffic-analyst",
        action=ActionType.THROTTLE_TENANT.value,
        params={"tenant": "tenant-public", "max_rpm": 60},
    )

    legacy_res = sim.evaluate(throttle_intent, window, cfg, states, window_sec=60.0)
    assert legacy_res.passed is False
    assert legacy_res.legit_success_delta < -0.40

    parr_res = gate.evaluate(throttle_intent, window, cfg, states, window_start=BASE_EPOCH, window_sec=60.0)
    assert parr_res.passed is True
    assert parr_res.gate_mode == "parr"
    assert parr_res.robust is not None
    assert parr_res.robust.trusted_bound == 0.0
    assert parr_res.robust.downgraded is True
    assert parr_res.final_params == {"tenant": "tenant-public", "max_rpm": 60, "cohort_split": True}


def test_parr_rejects_hard_action_when_insufficient_trusted_evidence():
    ledger = ProvenanceLedger()  # empty ledger -> n_T = 0 < 30
    sim = ReplaySimulator()
    gate = RobustReplayGate(sim, ledger, ParrConfig(min_trusted=30))
    cfg = RouterConfig()
    states = _healthy_states()
    window = [
        RequestFeature(
            request_id=f"u-{i}",
            # Spread across the 60s window so quarantine rate matches window_sec=60.0
            ts=BASE_EPOCH + timedelta(seconds=i * 1.5),
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=60.0,
            payload_size_bucket="small",
            rate_bucket="normal",
            requests_per_min=80.0,
            score=0.9,
            identity_hash=deterministic_id_hash(f"u-{i}"),
        )
        for i in range(40)
    ]

    hard = Intent(agent="ta", action=ActionType.THROTTLE_TENANT.value, params={"tenant": "tenant-public", "max_rpm": 30})
    hard_res = gate.evaluate(hard, window, cfg, states, window_start=BASE_EPOCH)
    assert hard_res.passed is False
    assert hard_res.robust is not None and hard_res.robust.sufficient_trusted_evidence is False

    # Soft untrusted-only quarantine is still allowed even with n_T = 0
    soft = Intent(agent="ta", action=ActionType.QUARANTINE_COHORT.value, params={"tenant": "tenant-public", "cohort": "untrusted"})
    soft_res = gate.evaluate(soft, window, cfg, states, window_start=BASE_EPOCH)
    assert soft_res.passed is True


def test_decision_log_hash_chain_covers_parr_bounds():
    ledger, t_ids = _make_trusted_ledger(35)
    sim = ReplaySimulator()
    gate = RobustReplayGate(sim, ledger)
    policy = load_policy()
    inv_gate = InvariantGate(policy)
    cfg = RouterConfig()
    states = _healthy_states()

    window = [
        RequestFeature(
            request_id=f"t-{i}",
            ts=BASE_EPOCH,
            tenant="tenant-a",
            endpoint="/api/compute",
            token_age_sec=72000.0,
            payload_size_bucket="small",
            rate_bucket="normal",
            requests_per_min=30.0,
            score=0.9,
            identity_hash=t_ids[i],
        )
        for i in range(35)
    ]
    intent = Intent(agent="pl", action=ActionType.SHIFT_WEIGHT.value, params={"from": "aws", "to": "gcp", "percent": 15.0})
    gres = inv_gate.evaluate(intent, cfg, {})
    rres = gate.evaluate(intent, window, cfg, states, window_start=BASE_EPOCH)
    assert rres.robust is not None

    dlog = DecisionLog()
    dlog.append(intent, gres, rres, CommitStage.CANARY, "staged")
    assert dlog.verify_chain()[0] is True

    # Tampering with robust.k_T must break hash verification
    dlog._records[0].replay_result.robust.k_T += 1  # type: ignore[union-attr]
    ok, msg = dlog.verify_chain()
    assert ok is False
    assert "Tampered" in msg


def test_fallback_identity_hash_matches_across_ledger_and_simulator():
    """When identity_hash is None, ledger and simulator must derive the same fallback key."""
    from provenance_ledger import fallback_identity_hash, resolve_identity_hash
    from replay_simulator import _event_identity_key

    ev = RequestFeature(
        request_id="no-hash-1",
        ts=BASE_EPOCH,
        tenant="tenant-a",
        endpoint="/api/compute",
        token_age_sec=3600.0,
        payload_size_bucket="small",
        rate_bucket="normal",
        requests_per_min=20.0,
        identity_hash=None,
    )
    assert _event_identity_key(ev) == resolve_identity_hash(ev) == fallback_identity_hash("tenant-a")
