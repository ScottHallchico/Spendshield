"""Tests for Phase 5 research utilities: trace loaders, stats, CCV-style gate, and cloud_validation guards."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_RES_DIR = str(_ROOT / "experiments" / "research")
if _RES_DIR not in sys.path:
    sys.path.insert(0, _RES_DIR)

from cloud_validation import run_cloud_validation
from gates import CCVStyleGate
from replay_simulator import ReplaySimulator
from scenarios import generate_scenario
from spendshield_core.schemas import ActionType, Intent, RouterConfig
from spendshield_core.views import to_observable
from stats import bootstrap_ci, holm_bonferroni, paired_wilcoxon
from workloads import load_azure_2019, load_minute_counts, load_workload_arrival


def test_workload_loaders_azure_generic_and_fallback(tmp_path: Path):
    # Synthetic fallback
    counts, meta = load_workload_arrival(None, seed=7, ticks=12)
    assert len(counts) == 12
    assert meta["source"] == "synthetic_diurnal_fallback"

    # Azure 2019 format
    az = tmp_path / "azure.csv"
    az.write_text(
        "HashOwner,HashApp,HashFunction,Trigger,1,2,3,4\n"
        "o1,a1,f1,http,10,20,30,40\n"
        "o1,a1,f2,timer,5,5,5,5\n",
        encoding="utf-8",
    )
    c_az, m_az = load_azure_2019(az, ticks=8, target_mean=40.0)
    assert len(c_az) == 8
    assert m_az["source"] == "azure_functions_2019"

    # Generic minute,count CSV (Huawei-style)
    hw = tmp_path / "huawei.csv"
    hw.write_text("minute,count\n0,100\n1,200\n2,150\n", encoding="utf-8")
    c_hw, m_hw = load_minute_counts(hw, ticks=6, target_mean=50.0)
    assert len(c_hw) == 6
    assert m_hw["source"] == "minute_counts_csv"


def test_stats_bootstrap_wilcoxon_and_holm():
    ci = bootstrap_ci([1.0, 2.0, 3.0, 4.0, 5.0], n_resamples=2000, seed=42)
    assert ci["lo"] <= ci["mean"] <= ci["hi"]
    assert ci["n"] == 5

    w_same = paired_wilcoxon([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
    assert w_same["p_value"] == 1.0

    w_diff = paired_wilcoxon([10.0 + i for i in range(15)], [1.0 + i for i in range(15)])
    assert w_diff["p_value"] < 0.01

    adj = holm_bonferroni([0.005, 0.02, 0.40])
    assert adj[0] <= adj[1] <= adj[2]
    assert adj[0] == pytest.approx(0.015, abs=1e-6)


def test_ccv_style_gate_applies_conformal_margin():
    sim = ReplaySimulator()
    gate = CCVStyleGate(sim, alpha=0.10, residuals=[0.008, 0.010, 0.012, 0.014, 0.016])
    assert gate.q_hat > 0.0
    wl = generate_scenario("normal_load", seed=42, scale=60)
    obs = to_observable(wl.events)
    intent = Intent(agent="pl", action=ActionType.SHIFT_WEIGHT.value, params={"from": "aws", "to": "gcp", "percent": 15.0})
    res = gate.evaluate(intent, obs, RouterConfig(), wl.cloud_states)
    assert res.gate_mode == "ccv_reimpl"


def test_cloud_validation_dry_run_and_live_safety_guards(tmp_path: Path):
    plan = run_cloud_validation(
        base_url="http://localhost:8001",
        max_requests=500,
        max_usd=0.50,
        live=False,
        out_dir=tmp_path,
    )
    assert plan["mode"] == "dry_run"
    assert plan["scheduled_requests"] <= 500

    # Refuses live mode without explicit ownership confirmation
    with pytest.raises(RuntimeError, match="i-own-these-endpoints"):
        run_cloud_validation(
            base_url="https://example.com",
            live=True,
            i_own_these_endpoints=False,
            out_dir=tmp_path,
        )

    # Refuses if conservative cost exceeds --max-usd
    with pytest.raises(ValueError, match="max-usd"):
        run_cloud_validation(
            base_url="http://localhost:8001",
            max_usd=0.00001,
            live=False,
            out_dir=tmp_path,
        )


def test_sleeper_respects_explicit_zero_aging_even_with_gate_knowledge():
    """Regression: RQ4 aging_days=0.0 must produce no prehistory even for Knowledge.GATE."""
    import random
    from adversaries import AdversaryConfig, Knowledge, make_adversary
    from scenarios import BASE_EPOCH
    from datetime import timedelta

    adv = make_adversary(
        AdversaryConfig(
            kind="A5",
            knowledge=Knowledge.GATE,
            aging_days=0.0,
            aging_req_per_day=0,
            n_identities=10,
            seed=42,
        )
    )
    assert adv.prehistory(BASE_EPOCH - timedelta(days=7), BASE_EPOCH, random.Random(42)) == []


def test_oracle_label_gate_preserves_labels_across_rolling_window():
    """Regression: oracle_label_gate must not default previous-tick attack requests to 'legit'."""
    from adversaries import AdversaryConfig, Knowledge, make_adversary
    from baselines import run_baseline_episode
    from workloads import load_workload_arrival

    arrival, _ = load_workload_arrival(None, seed=42, ticks=16)
    adv_oracle = make_adversary(
        AdversaryConfig(kind="A3", attack_fraction=0.45, knowledge=Knowledge.FEATURES, seed=3000)
    )
    ep_oracle = run_baseline_episode("oracle_label_gate", "normal_load", 3000, ticks=16, adversary=adv_oracle, arrival=arrival)

    # With rolling labels preserved, OracleLabelGate must approve throttle_tenant into canary
    # (even though the label-free canary subsequently rolls it back without provenance).
    assert any(d["action"] == "throttle_tenant" and d["stage"] == "canary" for d in ep_oracle.decision_trace)
    assert not any(d["action"] == "throttle_tenant" and d["stage"] == "rejected" for d in ep_oracle.decision_trace)
