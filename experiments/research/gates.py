"""Unified GateAdapter implementations for research baselines (Legacy, Oracle, CCV-style reimpl, PARR)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol

import numpy as np

from provenance_ledger import ProvenanceLedger
from replay_simulator import ReplaySimulator
from replay_simulator.robust import ParrConfig, RobustReplayGate
from spendshield_core.schemas import CloudName, CloudState, Intent, ReplayResult, RequestFeature, RouterConfig


class GateAdapter(Protocol):
    def evaluate(
        self,
        intent: Intent,
        window: list[RequestFeature],
        current_config: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
        *,
        window_start: datetime | None = None,
        window_sec: float = 60.0,
        oracle_labels_map: dict[str, str] | None = None,
    ) -> ReplayResult: ...


class LegacyReplayGate:
    """Label-free current SpendShield replay gate (proxy: score >= 0.5)."""

    def __init__(self, sim: ReplaySimulator) -> None:
        self.sim = sim

    def evaluate(
        self,
        intent: Intent,
        window: list[RequestFeature],
        current_config: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
        *,
        window_start: datetime | None = None,
        window_sec: float = 60.0,
        oracle_labels_map: dict[str, str] | None = None,
    ) -> ReplayResult:
        del window_start, oracle_labels_map
        return self.sim.evaluate(
            intent, window, current_config, cloud_states, window_sec=window_sec, gate_mode="legacy"
        )


class OracleLabelGate:
    """Upper-bound reference gate with access to ground-truth labels (experiments only)."""

    def __init__(self, sim: ReplaySimulator) -> None:
        self.sim = sim

    def evaluate(
        self,
        intent: Intent,
        window: list[RequestFeature],
        current_config: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
        *,
        window_start: datetime | None = None,
        window_sec: float = 60.0,
        oracle_labels_map: dict[str, str] | None = None,
    ) -> ReplayResult:
        del window_start
        lmap = oracle_labels_map or {}
        return self.sim.evaluate(
            intent,
            window,
            current_config,
            cloud_states,
            legit_fn=lambda e: lmap.get(e.request_id, "legit") == "legit",
            window_sec=window_sec,
            gate_mode="oracle",
        )


class CCVStyleGate:
    """Our reimplementation of a CCV-style split-conformal counterfactual verifier.

    Calibrates a conformal safety margin q_hat from attack-free replay-vs-canary residuals of
    legit_success_delta at miscoverage level alpha (default 0.10). Approves only if
    (pred_delta - q_hat >= -0.03) and resource invariants hold. Note: has no adversarial traffic
    or identity-provenance model.
    """

    def __init__(
        self,
        sim: ReplaySimulator,
        *,
        alpha: float = 0.10,
        residuals: list[float] | None = None,
    ) -> None:
        self.sim = sim
        self.alpha = float(alpha)
        # Online non-conformity residuals |predicted_delta - observed_canary_delta|.
        # Starts empty (no hardcoded magic values) unless explicitly supplied for offline tests.
        self.residuals: list[float] = list(residuals) if residuals is not None else []

    def update_residual(self, predicted_delta: float, observed_delta: float) -> float:
        """Record a live label-free replay-vs-canary residual to calibrate q_hat online."""
        err = abs(float(predicted_delta) - float(observed_delta))
        self.residuals.append(err)
        if len(self.residuals) > 200:
            self.residuals.pop(0)
        return self.q_hat

    @property
    def q_hat(self) -> float:
        if not self.residuals:
            return 0.0
        n = len(self.residuals)
        level = min(1.0, ((1.0 - self.alpha) * (n + 1)) / n)
        return float(np.quantile(np.array(self.residuals, dtype=float), level))

    def evaluate(
        self,
        intent: Intent,
        window: list[RequestFeature],
        current_config: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
        *,
        window_start: datetime | None = None,
        window_sec: float = 60.0,
        oracle_labels_map: dict[str, str] | None = None,
    ) -> ReplayResult:
        del window_start, oracle_labels_map
        base_res = self.sim.evaluate(
            intent, window, current_config, cloud_states, window_sec=window_sec, gate_mode="ccv_reimpl"
        )
        q = self.q_hat
        reasons = list(base_res.reasons)
        lower_bound_delta = base_res.legit_success_delta - q
        if lower_bound_delta < -0.03 and not any("conformal" in r for r in reasons):
            reasons.append(
                f"CCV-style conformal lower bound {lower_bound_delta:.4f} (delta={base_res.legit_success_delta:.4f}, q_hat={q:.4f}) < -0.03"
            )
        return base_res.model_copy(
            update={
                "passed": len(reasons) == 0,
                "reasons": reasons,
                "gate_mode": "ccv_reimpl",
            }
        )


class ParrGate:
    """Thin adapter around RobustReplayGate matching the GateAdapter protocol."""

    def __init__(
        self,
        sim: ReplaySimulator,
        ledger: ProvenanceLedger,
        cfg: ParrConfig | None = None,
        *,
        calibrator: Any = None,
        m_bar_override: float | None = None,
    ) -> None:
        self.inner = RobustReplayGate(
            sim,
            ledger,
            cfg or ParrConfig(),
            calibrator=calibrator,
            m_bar_override=m_bar_override,
        )

    @property
    def stats(self) -> Any:
        return self.inner.stats

    def evaluate(
        self,
        intent: Intent,
        window: list[RequestFeature],
        current_config: RouterConfig,
        cloud_states: dict[CloudName, CloudState],
        *,
        window_start: datetime | None = None,
        window_sec: float = 60.0,
        oracle_labels_map: dict[str, str] | None = None,
    ) -> ReplayResult:
        return self.inner.evaluate(
            intent,
            window,
            current_config,
            cloud_states,
            window_start=window_start,
            window_sec=window_sec,
            oracle_labels_map=oracle_labels_map,
        )

    def recheck_active(
        self,
        active_actions: list[Any],
        base_config: RouterConfig,
        window: list[RequestFeature],
        cloud_states: dict[CloudName, CloudState],
        *,
        now: datetime,
        window_start: datetime | None = None,
        window_sec: float = 60.0,
    ) -> tuple[list[Any], RouterConfig, list[dict[str, Any]]]:
        return self.inner.recheck_active(
            active_actions,
            base_config,
            window,
            cloud_states,
            now=now,
            window_start=window_start,
            window_sec=window_sec,
        )
