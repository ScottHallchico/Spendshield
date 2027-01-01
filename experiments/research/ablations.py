"""Phase 5 PARR ablations: no-downgrade, no-calibration, no-canary, trust-age sweep, wrong m_bar sweep."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from adversaries import AdversaryConfig, Knowledge, make_adversary
from baselines import run_baseline_episode
from timeloop import EpisodeResult


@dataclass(frozen=True)
class AblationSpec:
    name: str
    allow_downgrade: bool = True
    disable_calibration: bool = False
    disable_canary: bool = False
    trust_min_age_sec: float | None = None
    m_bar_scale: float | None = None
    scenario: str = "flash_crowd_newcomers"
    drift_tick: int | None = None
    drift_latency_mult: float = 1.0


ABLATION_SPECS: list[AblationSpec] = [
    AblationSpec("parr_full"),
    AblationSpec("parr_no_downgrade", allow_downgrade=False),
    AblationSpec("parr_no_calibration", disable_calibration=True),
    AblationSpec("parr_no_canary", disable_canary=True),
    # Targeted stress pairs that directly exercise downgrade (sole throttle_tenant action) and calibration (mid-episode drift)
    AblationSpec("downgrade_stress_on", allow_downgrade=True, scenario="downgrade_scenario"),
    AblationSpec("downgrade_stress_off", allow_downgrade=False, scenario="downgrade_scenario"),
    AblationSpec("calibration_drift_on", disable_calibration=False, drift_tick=6, drift_latency_mult=2.5),
    AblationSpec("calibration_drift_off", disable_calibration=True, drift_tick=6, drift_latency_mult=2.5),
    AblationSpec("trust_age_1h", trust_min_age_sec=3600.0),
    AblationSpec("trust_age_6h", trust_min_age_sec=21600.0),
    AblationSpec("trust_age_24h", trust_min_age_sec=86400.0),
    AblationSpec("trust_age_72h", trust_min_age_sec=259200.0),
    AblationSpec("mbar_x0.25", m_bar_scale=0.25),
    AblationSpec("mbar_x0.5", m_bar_scale=0.5),
    AblationSpec("mbar_x2.0", m_bar_scale=2.0),
    AblationSpec("mbar_x4.0", m_bar_scale=4.0),
]


def run_ablation_task(args: tuple[str, int, int, list[int] | None]) -> dict[str, Any]:
    spec_name, seed, ticks, arrival = args
    spec = next(s for s in ABLATION_SPECS if s.name == spec_name)

    use_arrival = None if spec.scenario == "downgrade_scenario" else arrival
    af = 0.25 if spec.scenario == "downgrade_scenario" else 0.45
    adv_plain = make_adversary(
        AdversaryConfig(
            kind="A3",
            attack_fraction=af,
            knowledge=Knowledge.FEATURES,
            seed=seed,
        )
    )
    plain_ep = run_baseline_episode("plain_autoscaler", spec.scenario, seed, ticks=ticks, adversary=adv_plain, arrival=use_arrival)

    adv = make_adversary(
        AdversaryConfig(
            kind="A3",
            attack_fraction=af,
            knowledge=Knowledge.FEATURES,
            seed=seed,
        )
    )
    ep: EpisodeResult = run_baseline_episode(
        "parr",
        spec.scenario,
        seed,
        ticks=ticks,
        adversary=adv,
        arrival=use_arrival,
        plain_reference=plain_ep.per_tick,
        parr_allow_downgrade=spec.allow_downgrade,
        trust_min_age_sec=spec.trust_min_age_sec,
        m_bar_scale=spec.m_bar_scale,
        disable_calibration=spec.disable_calibration,
        disable_canary=spec.disable_canary,
        drift_tick=spec.drift_tick,
        drift_latency_mult=spec.drift_latency_mult,
    )
    reverted_n = sum(1 for d in ep.decision_trace if d.get("stage") == "reverted")
    expired_n = sum(1 for d in ep.decision_trace if d.get("stage") == "expired")
    return {
        "ablation": spec.name,
        "scenario": spec.scenario,
        "seed": seed,
        "trusted_legit_success": ep.trusted_legit_success_rate,
        "newcomer_legit_success": ep.newcomer_legit_success_rate if ep.newcomer_legit_success_rate is not None else 1.0,
        "attack_cost_usd": ep.attack_cost_usd,
        "total_cost_usd": ep.total_cost_usd,
        "ttm_sec": ep.ttm_sec,
        "ttm_censored": ep.ttm_censored,
        "rolled_back": ep.rolled_back,
        "promoted": ep.promoted,
        "reverted": reverted_n,
        "expired": expired_n,
        "downgraded": ep.parr_stats.get("downgraded", 0),
        "rejected_trusted": ep.parr_stats.get("rejected_trusted_bound", 0),
        "rejected_untrusted": ep.parr_stats.get("rejected_untrusted_bound", 0),
        "rejected_insufficient": ep.parr_stats.get("rejected_insufficient_trusted", 0),
    }
