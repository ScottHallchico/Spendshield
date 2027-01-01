"""Tests for the 2x4 factorial design (gate x post-promotion re-check)."""

from __future__ import annotations

import sys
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

from adversaries import AdversaryConfig, Knowledge, make_adversary
from baselines import GATE_BASELINES, run_baseline_episode
from factorial_2x4 import compute_decomposition
from workloads import load_workload_arrival


def test_enable_recheck_factor_applies_independently_to_all_gate_baselines():
    arr, _ = load_workload_arrival(None, seed=42, ticks=24)

    # Turning re-check OFF on parr must eliminate all reverted/expired events
    adv_off = make_adversary(AdversaryConfig(kind="A3", attack_fraction=0.45, knowledge=Knowledge.FEATURES, seed=3000))
    ep_parr_off = run_baseline_episode(
        "parr", "flash_crowd_newcomers", 3000, ticks=24, adversary=adv_off, arrival=arr, enable_recheck=False
    )
    assert not any(d.get("stage") in ("reverted", "expired") for d in ep_parr_off.decision_trace)

    # Turning re-check ON must enable reverted/expired events on non-PARR gate baselines too
    adv_on = make_adversary(AdversaryConfig(kind="A3", attack_fraction=0.45, knowledge=Knowledge.FEATURES, seed=3000))
    ep_oracle_on = run_baseline_episode(
        "oracle_label_gate", "flash_crowd_newcomers", 3000, ticks=24, adversary=adv_on, arrival=arr, enable_recheck=True
    )
    assert any(d.get("stage") in ("reverted", "expired") for d in ep_oracle_on.decision_trace)
    assert ep_oracle_on.trusted_legit_success_rate > 0.90


def test_factorial_decomposition_exact_identities():
    rows = []
    # Seed 1: parr(off=0.80, on=0.95), base(off=0.60, on=0.85) -> gate@0=0.20, gate@1=0.10, interaction=-0.10
    data = {
        ("parr", 0): 0.80,
        ("parr", 1): 0.95,
        ("replay_gate", 0): 0.60,
        ("replay_gate", 1): 0.85,
        ("ccv_conformal", 0): 0.60,
        ("ccv_conformal", 1): 0.85,
        ("oracle_label_gate", 0): 0.60,
        ("oracle_label_gate", 1): 0.85,
    }
    for g in GATE_BASELINES:
        for rc in (0, 1):
            rows.append({"gate": g, "recheck": rc, "seed": 1, "m": data[(g, rc)]})
    dec = compute_decomposition(rows, "m")
    assert abs(dec["recheck_effect"]["parr"]["diff_ci95"]["mean"] - 0.15) < 1e-6
    assert abs(dec["recheck_effect"]["replay_gate"]["diff_ci95"]["mean"] - 0.25) < 1e-6
    assert abs(dec["gate_effect_parr_minus_base"]["recheck=0"]["replay_gate"]["diff_ci95"]["mean"] - 0.20) < 1e-6
    assert abs(dec["gate_effect_parr_minus_base"]["recheck=1"]["replay_gate"]["diff_ci95"]["mean"] - 0.10) < 1e-6
    assert abs(dec["interaction_parr_vs_base_x_recheck"]["replay_gate"]["mean"] - (-0.10)) < 1e-6
