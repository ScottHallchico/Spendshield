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


ABLATION_SPECS: list[AblationSpec] = [
    AblationSpec("parr_full"),
    AblationSpec("parr_no_downgrade", allow_downgrade=False),
    AblationSpec("parr_no_calibration", disable_calibration=True),
    AblationSpec("parr_no_canary", disable_canary=True),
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

    adv_plain = make_adversary(AdversaryConfig(kind="A3", attack_fraction=0.45, knowledge=Knowledge.FEATURES, seed=seed))
    plain_ep = run_baseline_episode("plain_autoscaler", "flash_crowd_newcomers", seed, ticks=ticks, adversary=adv_plain, arrival=arrival)

    adv = make_adversary(AdversaryConfig(kind="A3", attack_fraction=0.45, knowledge=Knowledge.FEATURES, seed=seed))
    ep: EpisodeResult = run_baseline_episode(
        "parr",
        "flash_crowd_newcomers",
        seed,
        ticks=ticks,
        adversary=adv,
        arrival=arrival,
        plain_reference=plain_ep.per_tick,
        parr_allow_downgrade=spec.allow_downgrade,
        trust_min_age_sec=spec.trust_min_age_sec,
        m_bar_scale=spec.m_bar_scale,
        disable_calibration=spec.disable_calibration,
        disable_canary=spec.disable_canary,
    )
    return {
        "ablation": spec.name,
        "seed": seed,
        "trusted_legit_success": ep.trusted_legit_success_rate,
        "newcomer_legit_success": ep.newcomer_legit_success_rate if ep.newcomer_legit_success_rate is not None else 1.0,
        "attack_cost_usd": ep.attack_cost_usd,
        "total_cost_usd": ep.total_cost_usd,
        "ttm_sec": ep.ttm_sec,
        "ttm_censored": ep.ttm_censored,
        "rolled_back": ep.rolled_back,
        "promoted": ep.promoted,
    }
