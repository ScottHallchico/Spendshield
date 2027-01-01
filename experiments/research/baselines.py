"""8 research baselines runner built on experiments/timeloop.py."""

from __future__ import annotations

from typing import Any

from gates import CCVStyleGate, LegacyReplayGate, OracleLabelGate, ParrGate
from provenance_ledger import ProvenanceLedger
from replay_simulator.calibration import OnlineRiskCalibrator
from replay_simulator.robust import ParrConfig
from spendshield_core.policy import InvariantPolicy, load_policy
from timeloop import EpisodeResult, TickOracleRecord, run_episode

RESEARCH_BASELINES = [
    "plain_autoscaler",
    "static_rate_limit",
    "rules_only",
    "replay_gate",
    "ccv_conformal",
    "trusted_allowlist",
    "parr",
    "oracle_label_gate",
]


def _make_ledger(wl: Any, pol: InvariantPolicy, trust_min_age_sec: float | None = None) -> ProvenanceLedger:
    rr = pol.robust_replay
    ledger = ProvenanceLedger(
        trust_min_age_sec=trust_min_age_sec if trust_min_age_sec is not None else rr.trust_min_age_sec,
        trust_min_successes=rr.trust_min_successes,
    )
    ledger.seed_history(wl.prehistory, baseline_newcomer_counts=wl.baseline_newcomer_counts)
    return ledger


def _make_calibrator(pol: InvariantPolicy) -> OnlineRiskCalibrator:
    rr = pol.robust_replay
    oc = rr.online_calibration
    return OnlineRiskCalibrator(
        delta_T=rr.delta_trusted,
        delta_U_init=rr.delta_untrusted,
        target_miscoverage=oc.target_miscoverage,
        step=oc.step,
        delta_U_min=oc.delta_untrusted_min,
        delta_U_max=oc.delta_untrusted_max,
    )


GATE_BASELINES = (
    "replay_gate",
    "ccv_conformal",
    "oracle_label_gate",
    "parr",
)


def run_baseline_episode(
    baseline: str,
    scenario: str,
    seed: int,
    *,
    ticks: int = 24,
    adversary: Any = None,
    arrival: list[int] | None = None,
    plain_reference: list[TickOracleRecord] | None = None,
    ccv_residuals: list[float] | None = None,
    parr_allow_downgrade: bool = True,
    trust_min_age_sec: float | None = None,
    m_bar_scale: float | None = None,
    m_bar_override: float | None = None,
    disable_calibration: bool = False,
    disable_canary: bool = False,
    enable_recheck: bool | None = None,
    drift_tick: int | None = None,
    drift_latency_mult: float = 1.0,
) -> EpisodeResult:
    pol = load_policy()

    ledger_factory = None
    calibrator_factory = None
    gate_factory = None

    # Fair comparison: every gate-based baseline shares the exact same ProvenanceLedger
    # so all four receive identical trusted sets, untrusted_share, and candidate actions.
    if baseline in ("trusted_allowlist",) + GATE_BASELINES:
        ledger_factory = lambda wl, p: _make_ledger(wl, p, trust_min_age_sec=trust_min_age_sec)

    if baseline == "replay_gate":
        gate_factory = lambda sim, _l, _p, _c: LegacyReplayGate(sim)
    elif baseline == "oracle_label_gate":
        gate_factory = lambda sim, _l, _p, _c: OracleLabelGate(sim)
    elif baseline == "ccv_conformal":
        gate_factory = lambda sim, _l, _p, _c: CCVStyleGate(sim, alpha=0.10, residuals=ccv_residuals)
    elif baseline == "parr":
        if not disable_calibration:
            calibrator_factory = _make_calibrator

        def _parr_factory(sim, ledger, p, cal):
            rr = p.robust_replay
            m_override = m_bar_override
            if m_override is None and m_bar_scale is not None:
                base_m = ledger.newcomer_quantile(q=rr.newcomer_quantile, default=rr.default_m_bar)
                m_override = max(1.0, round(base_m * m_bar_scale, 2))
            return ParrGate(
                sim,
                ledger,
                ParrConfig(
                    delta_T=rr.delta_trusted,
                    delta_U=rr.delta_untrusted,
                    min_trusted=rr.min_trusted_requests,
                    allow_downgrade=parr_allow_downgrade,
                    m_bar_quantile=rr.newcomer_quantile,
                    default_m_bar=rr.default_m_bar,
                ),
                calibrator=cal,
                m_bar_override=m_override,
            )

        gate_factory = _parr_factory

    return run_episode(
        scenario,
        baseline,
        seed,
        ticks=ticks,
        adversary=adversary,
        arrival=arrival,
        policy=pol,
        gate_factory=gate_factory,
        ledger_factory=ledger_factory,
        calibrator_factory=calibrator_factory,
        plain_reference=plain_reference,
        disable_canary=disable_canary,
        enable_recheck=enable_recheck,
        drift_tick=drift_tick,
        drift_latency_mult=drift_latency_mult,
    )
