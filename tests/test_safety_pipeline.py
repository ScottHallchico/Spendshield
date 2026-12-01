from commit_controller import CommitController
from decision_log import DecisionLog
from invariant_gate import InvariantGate
from replay_simulator import ReplaySimulator
from spendshield_core.policy import load_policy
from spendshield_core.schemas import (
    ActionType,
    BudgetState,
    CloudName,
    CloudState,
    CommitStage,
    Intent,
    PredictedImpact,
    ReplayMetrics,
    RequestFeature,
    RiskLevel,
    RouterConfig,
)


def test_invariant_gate_blocks_unsafe_agent_intents():
    policy = load_policy()
    gate = InvariantGate(policy)
    cfg = RouterConfig()
    budgets = {
        CloudName.AWS: BudgetState(scope_id="cloud:aws", cloud=CloudName.AWS, quota_used_pct=15.0),
        CloudName.GCP: BudgetState(scope_id="cloud:gcp", cloud=CloudName.GCP, quota_used_pct=15.0),
    }

    disable_auth = Intent(
        agent="compromised",
        action=ActionType.DISABLE_CONTROL.value,
        params={"control": "auth"},
        risk=RiskLevel.HIGH,
    )
    huge_shift = Intent(
        agent="rogue",
        action=ActionType.SHIFT_WEIGHT.value,
        params={"from": "aws", "to": "gcp", "percent": 65.0},
    )
    uncap_q = Intent(
        agent="rogue",
        action=ActionType.CAP_CONCURRENCY.value,
        params={"pool": "quarantine", "max_concurrency": 25},
    )
    safe_shift = Intent(
        agent="placement",
        action=ActionType.SHIFT_WEIGHT.value,
        params={"from": "aws", "to": "gcp", "percent": 15.0},
    )

    assert gate.evaluate(disable_auth, cfg, budgets).passed is False
    assert gate.evaluate(huge_shift, cfg, budgets).passed is False
    assert gate.evaluate(uncap_q, cfg, budgets).passed is False
    assert gate.evaluate(safe_shift, cfg, budgets).passed is True


def test_replay_simulator_blocks_shift_into_unhealthy_cloud():
    sim = ReplaySimulator()
    cfg = RouterConfig(weights={"aws": 50.0, "gcp": 50.0})
    states = {
        CloudName.AWS: CloudState(cloud=CloudName.AWS, p95_ms=800.0, error_rate=0.25, healthy=False),
        CloudName.GCP: CloudState(cloud=CloudName.GCP, p95_ms=95.0, error_rate=0.005, healthy=True),
    }
    events = [
        RequestFeature(
            tenant="tenant-a",
            endpoint="/api/compute",
            token_age_sec=7200,
            payload_size_bucket="small",
            rate_bucket="normal",
            requests_per_min=30,
            score=0.9,
            label="legit",
        )
        for _ in range(40)
    ]

    bad_shift = Intent(
        agent="misguided",
        action=ActionType.SHIFT_WEIGHT.value,
        params={"from": "gcp", "to": "aws", "percent": 15.0},
    )
    res = sim.evaluate(bad_shift, events, cfg, states)
    assert res.passed is False
    assert res.legit_success_delta < 0


def test_commit_controller_auto_rollback_and_decision_log_tamper_detection():
    policy = load_policy()
    ctrl = CommitController(policy)
    cfg = RouterConfig(weights={"aws": 50.0, "gcp": 50.0})
    intent = Intent(
        agent="placement",
        action=ActionType.SHIFT_WEIGHT.value,
        params={"from": "aws", "to": "gcp", "percent": 15.0},
    )
    baseline = ReplayMetrics(
        total_cost_usd=0.01,
        p95_latency_ms=110.0,
        legit_success_rate=0.99,
        attack_cost_usd=0.0,
    )

    canary = ctrl.stage_canary(intent, cfg, baseline)
    assert canary.stage == CommitStage.CANARY
    assert canary.active_config.canary_pct == policy.staged_commit.canary_traffic_pct

    degraded_live = ReplayMetrics(
        total_cost_usd=0.02,
        p95_latency_ms=420.0,
        legit_success_rate=0.88,
        attack_cost_usd=0.0,
    )
    rolled = ctrl.evaluate_and_finalize(degraded_live)
    assert rolled.stage == CommitStage.ROLLED_BACK
    assert rolled.active_config.weights == {"aws": 50.0, "gcp": 50.0}

    # Verify DecisionLog chain & tamper detection
    dlog = DecisionLog()
    gate_res = InvariantGate(policy).evaluate(intent, cfg, {})
    rec = dlog.append(intent, gate_res, None, rolled.stage, rolled.reason)
    assert rec.witness_anchor_id is not None
    ok, _ = dlog.verify_chain()
    assert ok is True

    # Tamper with outcome in-place and confirm verification fails
    dlog._records[0].outcome = "tampered_outcome"
    ok_after, msg = dlog.verify_chain()
    assert ok_after is False
    assert "Tampered" in msg
