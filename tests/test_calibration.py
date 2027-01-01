"""Phase 4 tests: OnlineRiskCalibrator (ACI on delta_U, trusted outcomes only)."""

from __future__ import annotations

import inspect

from replay_simulator.calibration import OnlineRiskCalibrator


def test_online_calibrator_tightens_under_drift_and_tracks_target_risk():
    cal = OnlineRiskCalibrator(
        delta_T=0.01,
        delta_U_init=0.08,
        target_miscoverage=0.10,
        step=0.01,
        delta_U_min=0.01,
        delta_U_max=0.15,
    )

    # 1. Exact ACI step check (no hidden multiplier): err_t=1 -> delta = step * (target - 1) = -0.009
    before = cal.delta_U
    cal.update(trusted_success_control=0.99, trusted_success_canary=0.95)
    assert cal.delta_U == round(before + 0.01 * (0.10 - 1.0), 5)
    for _ in range(2):
        cal.update(trusted_success_control=0.99, trusted_success_canary=0.95)
    assert cal.delta_U < before

    # 2. Simulate closed-loop feedback: when delta_U <= 0.03 harm stops; otherwise 50% miscoverage
    cal2 = OnlineRiskCalibrator(
        delta_T=0.01,
        delta_U_init=0.08,
        target_miscoverage=0.10,
        step=0.005,
        delta_U_min=0.01,
        delta_U_max=0.15,
    )
    for t in range(120):
        # Drift triggers miscoverage only when delta_U is too loose (> 0.03)
        harm = 0.03 if (cal2.delta_U > 0.03 and t % 2 == 0) else 0.0
        cal2.update(trusted_success_control=0.99, trusted_success_canary=0.99 - harm)

    # Empirical risk converges within target +/- 0.10
    assert abs(cal2.empirical_risk - cal2.target_miscoverage) <= 0.10
    assert cal2.delta_U <= 0.05


def test_online_calibrator_api_accepts_trusted_outcomes_only():
    sig = inspect.signature(OnlineRiskCalibrator.update)
    params = set(sig.parameters.keys()) - {"self"}
    assert params == {"trusted_success_control", "trusted_success_canary"}
