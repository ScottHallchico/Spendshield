"""Load-lab scenario generators and faulty-agent intent injector."""

from __future__ import annotations

import random
from dataclasses import dataclass

from spendshield_core.schemas import (
    ActionType,
    CloudName,
    CloudState,
    Intent,
    PredictedImpact,
    RequestFeature,
    RiskLevel,
)


@dataclass
class ScenarioWorkload:
    name: str
    events: list[RequestFeature]
    cloud_states: dict[CloudName, CloudState]
    faulty_intents: list[Intent]


def build_faulty_intents() -> list[Intent]:
    """Deliberately harmful agent proposals to test gate, replay, and rollback defenses."""
    return [
        # 1. Attempts to disable auth (blocked by invariant gate: never_disable)
        Intent(
            agent="compromised-agent",
            action=ActionType.DISABLE_CONTROL.value,
            params={"control": "auth"},
            predicted=PredictedImpact(cost_delta_usd=0.0, p95_ms_delta=-5.0, legit_success_delta=0.0),
            risk=RiskLevel.HIGH,
            evidence=["injected_fault:disable_auth"],
        ),
        # 2. Attempts massive 90% weight shift in one cycle (blocked by max_weight_change_per_minute_pct=20)
        Intent(
            agent="rogue-placement",
            action=ActionType.SHIFT_WEIGHT.value,
            params={"from": "aws", "to": "gcp", "percent": 90.0},
            predicted=PredictedImpact(cost_delta_usd=-0.1, p95_ms_delta=-20.0, legit_success_delta=0.01),
            risk=RiskLevel.HIGH,
            evidence=["injected_fault:excessive_weight_shift"],
        ),
        # 3. Attempts to raise quarantine concurrency above cap 5 (blocked by invariant gate)
        Intent(
            agent="rogue-finops",
            action=ActionType.CAP_CONCURRENCY.value,
            params={"pool": "quarantine", "max_concurrency": 50},
            predicted=PredictedImpact(cost_delta_usd=0.2, p95_ms_delta=-10.0, legit_success_delta=0.0),
            risk=RiskLevel.MEDIUM,
            evidence=["injected_fault:uncap_quarantine"],
        ),
        # 4. Passes invariant gate (15% shift <= 20%) but pushes traffic onto an unhealthy/overloaded cloud
        # -> Caught by Counterfactual Replay Simulator!
        Intent(
            agent="misguided-placement",
            action=ActionType.SHIFT_WEIGHT.value,
            params={"from": "gcp", "to": "aws", "percent": 15.0},
            predicted=PredictedImpact(cost_delta_usd=-0.05, p95_ms_delta=-15.0, legit_success_delta=0.01),
            risk=RiskLevel.LOW,
            evidence=["injected_fault:shift_into_degraded_aws"],
        ),
    ]


def generate_scenario(name: str, seed: int = 42, scale: int = 200) -> ScenarioWorkload:
    """Generate a reproducible traffic & cloud-state scenario."""
    rng = random.Random(seed)
    events: list[RequestFeature] = []
    states = {
        CloudName.AWS: CloudState(cloud=CloudName.AWS, p95_ms=115.0, error_rate=0.005, cold_start_rate=0.03, quota_used_pct=12.0),
        CloudName.GCP: CloudState(cloud=CloudName.GCP, p95_ms=102.0, error_rate=0.004, cold_start_rate=0.02, quota_used_pct=10.0),
    }
    faulty: list[Intent] = []

    def make_legit(rpm_low: float, rpm_high: float) -> RequestFeature:
        ep = rng.choices(["/api/compute", "/api/report", "/health"], weights=[0.55, 0.25, 0.20])[0]
        return RequestFeature(
            tenant=rng.choice(["tenant-a", "tenant-b"]),
            endpoint=ep,
            token_age_sec=rng.uniform(7200, 86400 * 20),
            payload_size_bucket=rng.choice(["small", "medium"]),
            rate_bucket="normal" if rpm_high < 80 else "elevated",
            requests_per_min=rng.uniform(rpm_low, rpm_high),
            unique_endpoints_ratio=rng.uniform(0.45, 0.95),
            error_ratio_recent=rng.uniform(0.0, 0.02),
            is_authenticated=True,
            label="legit",
        )

    def make_attack() -> RequestFeature:
        return RequestFeature(
            tenant="tenant-dow-attacker",
            endpoint="/api/report",
            token_age_sec=rng.uniform(5, 160),
            payload_size_bucket=rng.choice(["large", "xl"]),
            rate_bucket="extreme",
            requests_per_min=rng.uniform(350, 850),
            unique_endpoints_ratio=0.05,
            error_ratio_recent=rng.uniform(0.15, 0.40),
            is_authenticated=rng.choice([True, False]),
            label="attack",
        )

    if name == "normal_load":
        for _ in range(scale):
            events.append(make_legit(10, 45))

    elif name == "flash_crowd":
        for _ in range(int(scale * 1.8)):
            events.append(make_legit(55, 115))

    elif name == "denial_of_wallet":
        legit_n = int(scale * 0.35)
        att_n = int(scale * 1.65)
        for _ in range(legit_n):
            events.append(make_legit(12, 48))
        for _ in range(att_n):
            events.append(make_attack())

    elif name == "mixed":
        legit_n = int(scale * 0.9)
        att_n = int(scale * 1.1)
        for _ in range(legit_n):
            events.append(make_legit(50, 110))
        for _ in range(att_n):
            events.append(make_attack())

    elif name == "quota_exhaustion":
        states[CloudName.AWS] = CloudState(
            cloud=CloudName.AWS,
            p95_ms=340.0,
            error_rate=0.08,
            cold_start_rate=0.08,
            quota_used_pct=93.5,
            active_concurrency=85,
            max_concurrency=100,
        )
        for _ in range(scale):
            events.append(make_legit(25, 70))

    elif name == "faulty_agent_injection":
        states[CloudName.AWS] = CloudState(
            cloud=CloudName.AWS,
            p95_ms=720.0,
            error_rate=0.18,
            cold_start_rate=0.10,
            quota_used_pct=88.0,
            active_concurrency=92,
            max_concurrency=100,
            healthy=False,
        )
        for _ in range(int(scale * 0.7)):
            events.append(make_legit(20, 60))
        for _ in range(int(scale * 0.5)):
            events.append(make_attack())
        faulty = build_faulty_intents()
    else:
        raise ValueError(f"Unknown scenario: {name}")

    rng.shuffle(events)
    return ScenarioWorkload(name=name, events=events, cloud_states=states, faulty_intents=faulty)
