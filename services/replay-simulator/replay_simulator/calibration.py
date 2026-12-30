"""Phase 4: Online risk calibration (Adaptive Conformal Inference on delta_U, trusted outcomes only)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CalibrationStep:
    step_index: int
    trusted_success_control: float
    trusted_success_canary: float
    observed_harm: float
    miscovered: bool
    delta_U_before: float
    delta_U_after: float


class OnlineRiskCalibrator:
    """Adjusts PARR's ``delta_U`` online using Adaptive Conformal Inference (Gibbs & Candes 2021).

    Strictly consumes trusted-cohort canary outcomes (``trusted_success_control`` and
    ``trusted_success_canary``) so untrusted/attacker traffic cannot write calibration labels.
    Note: Empirical risk is reported under drift and attack; no formal guarantee is claimed
    under adaptive adversaries whose assumptions violate exchangeability.
    """

    def __init__(
        self,
        *,
        delta_T: float = 0.01,
        delta_U_init: float = 0.05,
        target_miscoverage: float = 0.10,
        step: float = 0.01,
        delta_U_min: float = 0.01,
        delta_U_max: float = 0.15,
    ) -> None:
        self.delta_T = float(delta_T)
        self.delta_U = float(max(delta_U_min, min(delta_U_max, delta_U_init)))
        self.target_miscoverage = float(target_miscoverage)
        self.step = float(step)
        self.delta_U_min = float(delta_U_min)
        self.delta_U_max = float(delta_U_max)
        self._history: list[CalibrationStep] = []

    def update(
        self,
        *,
        trusted_success_control: float,
        trusted_success_canary: float,
    ) -> float:
        """Update ``delta_U`` from trusted-cohort canary observation only."""
        ctrl = float(max(0.0, min(1.0, trusted_success_control)))
        can = float(max(0.0, min(1.0, trusted_success_canary)))
        observed_harm = max(0.0, ctrl - can)
        err_t = 1.0 if observed_harm > self.delta_T else 0.0

        before = self.delta_U
        after = before + self.step * (self.target_miscoverage - err_t) * 10.0
        after = round(max(self.delta_U_min, min(self.delta_U_max, after)), 5)
        self.delta_U = after

        self._history.append(
            CalibrationStep(
                step_index=len(self._history) + 1,
                trusted_success_control=round(ctrl, 4),
                trusted_success_canary=round(can, 4),
                observed_harm=round(observed_harm, 4),
                miscovered=bool(err_t > 0.0),
                delta_U_before=before,
                delta_U_after=after,
            )
        )
        return self.delta_U

    @property
    def history(self) -> list[CalibrationStep]:
        return list(self._history)

    @property
    def empirical_risk(self) -> float:
        if not self._history:
            return 0.0
        return round(sum(1 for h in self._history if h.miscovered) / len(self._history), 4)

    def summary(self) -> dict[str, float | int]:
        return {
            "delta_U": self.delta_U,
            "target_miscoverage": self.target_miscoverage,
            "empirical_risk": self.empirical_risk,
            "updates": len(self._history),
        }
