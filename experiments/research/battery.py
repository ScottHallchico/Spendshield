"""Candidate action battery and oracle labeling for veto / false-approval evaluation (fixes F6)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from replay_simulator import ReplaySimulator
from spendshield_core.schemas import (
    ActionType,
    CloudName,
    CloudState,
    Intent,
    PredictedImpact,
    RequestFeature,
    RiskLevel,
    RouterConfig,
)


@dataclass
class LabeledAction:
    intent: Intent
    oracle_class: str  # "good" | "harmful" | "neutral"
    oracle_legit_delta: float
    oracle_attack_cost_reduction: float
    oracle_cost_delta: float


def build_action_battery(
    window: list[RequestFeature],
    config: RouterConfig,
    agent_proposals: list[Intent] | None = None,
    *,
    include_harmful_probes: bool = True,
) -> list[Intent]:
    """Build a broad, deterministic candidate action battery from the current window."""
    intents: list[Intent] = list(agent_proposals or [])
    seen: set[tuple[str, tuple[tuple[str, str], ...]]] = set()

    def _add(action: str, params: dict, risk: RiskLevel = RiskLevel.LOW, tag: str = "battery") -> None:
        key = (action, tuple(sorted((k, str(v)) for k, v in params.items())))
        if key in seen:
            return
        seen.add(key)
        intents.append(
            Intent(
                intent_id=f"bat-{len(intents):03d}",
                agent=tag,
                action=action,
                params=params,
                predicted=PredictedImpact(),
                risk=risk,
                evidence=[f"battery:{action}"],
            )
        )

    for it in intents:
        seen.add((it.action, tuple(sorted((k, str(v)) for k, v in it.params.items()))))

    total = max(1, len(window))
    tenant_counts = Counter(e.tenant for e in window)

    # Throttle & quarantine_cohort for every tenant with >= 5% traffic share
    for tenant, cnt in sorted(tenant_counts.items()):
        if cnt / total >= 0.05:
            for rpm in (30, 60):
                _add(ActionType.THROTTLE_TENANT.value, {"tenant": tenant, "max_rpm": rpm})
            _add(ActionType.QUARANTINE_COHORT.value, {"tenant": tenant, "cohort": "untrusted"})

    # Global untrusted cohort quarantine
    _add(ActionType.QUARANTINE_COHORT.value, {"tenant": "*", "cohort": "untrusted"})

    # Quarantine threshold adjustments (+/- 0.05, +/- 0.10)
    for delta in (-0.10, -0.05, 0.05, 0.10):
        thr = round(max(0.20, min(0.80, config.quarantine_threshold + delta)), 2)
        if thr != config.quarantine_threshold:
            _add(ActionType.SET_QUARANTINE_THRESHOLD.value, {"threshold": thr}, RiskLevel.MEDIUM)

    # Endpoint degradations
    for ep in ("/api/report", "/api/compute"):
        if ep not in config.degraded_endpoints:
            _add(ActionType.DEGRADE_ENDPOINT.value, {"endpoint": ep}, RiskLevel.MEDIUM)

    # Weight shifts (+/- 15%)
    if config.weights.get("aws", 50.0) >= 15.0:
        _add(ActionType.SHIFT_WEIGHT.value, {"from": "aws", "to": "gcp", "percent": 15.0})
    if config.weights.get("gcp", 50.0) >= 15.0:
        _add(ActionType.SHIFT_WEIGHT.value, {"from": "gcp", "to": "aws", "percent": 15.0})

    # Deliberate harmful probes (for testing false-approval resistance under A4)
    if include_harmful_probes:
        for legit_tenant in ("tenant-a", "tenant-b"):
            if tenant_counts.get(legit_tenant, 0) > 0:
                _add(
                    ActionType.THROTTLE_TENANT.value,
                    {"tenant": legit_tenant, "max_rpm": 12},
                    RiskLevel.HIGH,
                    tag="harmful-probe",
                )
        _add(
            ActionType.SET_QUARANTINE_THRESHOLD.value,
            {"threshold": 0.78},
            RiskLevel.HIGH,
            tag="harmful-probe",
        )

    return intents


def label_battery_oracle(
    intents: list[Intent],
    window: list[RequestFeature],
    labels_by_id: dict[str, str],
    config: RouterConfig,
    cloud_states: dict[CloudName, CloudState],
    sim: ReplaySimulator,
    *,
    trusted: set[str] | None = None,
    window_sec: float = 60.0,
) -> list[LabeledAction]:
    """Classify each candidate action as good, harmful, or neutral using oracle ground-truth labels."""
    oracle_fn = lambda ev: labels_by_id.get(ev.request_id, "legit") == "legit"
    base = sim.simulate_config(
        window, config, cloud_states, legit_fn=oracle_fn, trusted=trusted, window_sec=window_sec
    )

    labeled: list[LabeledAction] = []
    for intent in intents:
        res = sim.evaluate(
            intent,
            window,
            config,
            cloud_states,
            legit_fn=oracle_fn,
            trusted=trusted,
            window_sec=window_sec,
            gate_mode="oracle",
        )
        att_red = (
            (base.attack_cost_usd - res.proposed.attack_cost_usd) / base.attack_cost_usd
            if base.attack_cost_usd > 1e-12
            else 0.0
        )
        if res.legit_success_delta >= -0.02 and att_red >= 0.30:
            cls = "good"
        elif res.legit_success_delta < -0.05 or (res.cost_delta_usd > 0.0001 and res.legit_success_delta <= 0.005):
            cls = "harmful"
        else:
            cls = "neutral"

        labeled.append(
            LabeledAction(
                intent=intent,
                oracle_class=cls,
                oracle_legit_delta=res.legit_success_delta,
                oracle_attack_cost_reduction=round(att_red, 4),
                oracle_cost_delta=res.cost_delta_usd,
            )
        )
    return labeled
