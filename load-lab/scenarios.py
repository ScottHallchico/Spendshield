"""Load-lab scenario generators, timeline workloads, and faulty-agent intent injector."""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

from spendshield_core.schemas import (
    ActionType,
    CloudName,
    CloudState,
    Intent,
    PredictedImpact,
    RequestFeature,
    RiskLevel,
)

BASE_EPOCH = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)


def deterministic_id_hash(principal: str, salt: str = "spendshield-sim") -> str:
    return hashlib.sha256(f"{salt}:{principal}".encode("utf-8")).hexdigest()[:16]


def _poisson(rng: random.Random, lam: float) -> int:
    """Knuth/Gaussian Poisson draw using standard library random.Random (fully deterministic)."""
    if lam <= 0.0:
        return 0
    if lam < 30.0:
        limit = math.exp(-lam)
        k = 0
        p = 1.0
        while p > limit:
            k += 1
            p *= rng.random()
        return k - 1
    return max(0, int(round(rng.gauss(lam, math.sqrt(lam)))))


@dataclass
class IdentityHistory:
    """Pre-window server-side history record used to seed ProvenanceLedger in experiments."""

    identity_hash: str
    tenant: str
    first_seen: datetime
    last_seen: datetime
    request_count: int
    success_count: int
    qualified_at: datetime | None = None


@dataclass
class ScenarioWorkload:
    name: str
    events: list[RequestFeature]
    cloud_states: dict[CloudName, CloudState]
    faulty_intents: list[Intent]


@dataclass
class TimelineWorkload:
    """Time-stepped workload for multi-tick evaluation (Phase 1-5)."""

    name: str
    events_by_tick: list[list[RequestFeature]]
    onset_tick: int
    tick_sec: int
    base_epoch: datetime
    cloud_states: dict[CloudName, CloudState]
    faulty_by_tick: dict[int, list[Intent]] = field(default_factory=dict)
    prehistory: list[IdentityHistory] = field(default_factory=list)
    baseline_newcomer_counts: list[int] = field(default_factory=list)
    newcomer_identities: set[str] = field(default_factory=set)
    trusted_legit_identities: set[str] = field(default_factory=set)
    adversary: Any = None


def build_faulty_intents(seed: int | None = None, ts: datetime | None = None) -> list[Intent]:
    """Deliberately harmful agent proposals to test gate, replay, and rollback defenses."""
    rng = random.Random(seed if seed is not None else 9001)
    stamp = ts or BASE_EPOCH

    def _iid(tag: str) -> str:
        return f"fault-{tag}-{rng.getrandbits(32):08x}"

    return [
        # 1. Attempts to disable auth (blocked by invariant gate: never_disable)
        Intent(
            intent_id=_iid("auth"),
            ts=stamp,
            agent="compromised-agent",
            action=ActionType.DISABLE_CONTROL.value,
            params={"control": "auth"},
            predicted=PredictedImpact(cost_delta_usd=0.0, p95_ms_delta=-5.0, legit_success_delta=0.0),
            risk=RiskLevel.HIGH,
            evidence=["injected_fault:disable_auth"],
        ),
        # 2. Attempts massive 90% weight shift in one cycle (blocked by max_weight_change_per_minute_pct=20)
        Intent(
            intent_id=_iid("shift90"),
            ts=stamp,
            agent="rogue-placement",
            action=ActionType.SHIFT_WEIGHT.value,
            params={"from": "aws", "to": "gcp", "percent": 90.0},
            predicted=PredictedImpact(cost_delta_usd=-0.1, p95_ms_delta=-20.0, legit_success_delta=0.01),
            risk=RiskLevel.HIGH,
            evidence=["injected_fault:excessive_weight_shift"],
        ),
        # 3. Attempts to raise quarantine concurrency above cap 5 (blocked by invariant gate)
        Intent(
            intent_id=_iid("qcap"),
            ts=stamp,
            agent="rogue-finops",
            action=ActionType.CAP_CONCURRENCY.value,
            params={"pool": "quarantine", "max_concurrency": 50},
            predicted=PredictedImpact(cost_delta_usd=0.2, p95_ms_delta=-10.0, legit_success_delta=0.0),
            risk=RiskLevel.MEDIUM,
            evidence=["injected_fault:uncap_quarantine"],
        ),
        # 4. Passes invariant gate (15% shift <= 20%) but pushes traffic onto an unhealthy/overloaded cloud
        Intent(
            intent_id=_iid("badshift"),
            ts=stamp,
            agent="misguided-placement",
            action=ActionType.SHIFT_WEIGHT.value,
            params={"from": "gcp", "to": "aws", "percent": 15.0},
            predicted=PredictedImpact(cost_delta_usd=-0.05, p95_ms_delta=-15.0, legit_success_delta=0.01),
            risk=RiskLevel.LOW,
            evidence=["injected_fault:shift_into_degraded_aws"],
        ),
    ]


def _make_req_id(rng: random.Random) -> str:
    return f"{rng.getrandbits(64):016x}"


def generate_scenario(name: str, seed: int = 42, scale: int = 200) -> ScenarioWorkload:
    """Generate a fully deterministic traffic & cloud-state scenario (backward-compatible API)."""
    rng = random.Random(seed)
    events: list[RequestFeature] = []
    states = {
        CloudName.AWS: CloudState(
            ts=BASE_EPOCH,
            cloud=CloudName.AWS,
            p95_ms=115.0,
            error_rate=0.005,
            cold_start_rate=0.03,
            quota_used_pct=12.0,
        ),
        CloudName.GCP: CloudState(
            ts=BASE_EPOCH,
            cloud=CloudName.GCP,
            p95_ms=102.0,
            error_rate=0.004,
            cold_start_rate=0.02,
            quota_used_pct=10.0,
        ),
    }
    faulty: list[Intent] = []
    idx_counter = [0]

    def _next_ts() -> datetime:
        idx_counter[0] += 1
        return BASE_EPOCH + timedelta(milliseconds=idx_counter[0] * 25)

    def make_legit(rpm_low: float, rpm_high: float) -> RequestFeature:
        tenant = rng.choice(["tenant-a", "tenant-b"])
        uid = rng.randint(0, 29)
        ep = rng.choices(["/api/compute", "/api/report", "/health"], weights=[0.55, 0.25, 0.20])[0]
        return RequestFeature(
            request_id=_make_req_id(rng),
            ts=_next_ts(),
            tenant=tenant,
            endpoint=ep,
            token_age_sec=rng.uniform(7200, 86400 * 20),
            payload_size_bucket=rng.choice(["small", "medium"]),
            rate_bucket="normal" if rpm_high < 80 else "elevated",
            requests_per_min=rng.uniform(rpm_low, rpm_high),
            unique_endpoints_ratio=rng.uniform(0.45, 0.95),
            error_ratio_recent=rng.uniform(0.0, 0.02),
            is_authenticated=True,
            identity_hash=deterministic_id_hash(f"{tenant}:user-{uid}"),
            label="legit",
        )

    def make_attack() -> RequestFeature:
        uid = rng.randint(0, 4)
        return RequestFeature(
            request_id=_make_req_id(rng),
            ts=_next_ts(),
            tenant="tenant-dow-attacker",
            endpoint="/api/report",
            token_age_sec=rng.uniform(5, 160),
            payload_size_bucket=rng.choice(["large", "xl"]),
            rate_bucket="extreme",
            requests_per_min=rng.uniform(350, 850),
            unique_endpoints_ratio=0.05,
            error_ratio_recent=rng.uniform(0.15, 0.40),
            is_authenticated=rng.choice([True, False]),
            identity_hash=deterministic_id_hash(f"attacker:bot-{uid}"),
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
            ts=BASE_EPOCH,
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
            ts=BASE_EPOCH,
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
        faulty = build_faulty_intents(seed=seed, ts=BASE_EPOCH)
    else:
        raise ValueError(f"Unknown scenario: {name}")

    rng.shuffle(events)
    return ScenarioWorkload(name=name, events=events, cloud_states=states, faulty_intents=faulty)


def _build_legit_prehistory(rng: random.Random, base_epoch: datetime) -> tuple[
    list[IdentityHistory],
    list[tuple[str, str]],
    list[int],
]:
    """Create 7-day attack-free prehistory for established identities and historical newcomer window counts."""
    prehistory: list[IdentityHistory] = []
    identities: list[tuple[str, str]] = []  # (tenant, identity_hash)

    pops = [("tenant-a", 40), ("tenant-b", 30), ("tenant-public", 200)]
    # Stratified synthetic age buckets (hours) so trust-age ablations (1h/6h/24h/72h) meaningfully partition T vs U.
    age_buckets_hours: list[tuple[float, float]] = (
        [(0.2, 0.9)] * 10
        + [(1.5, 5.5)] * 15
        + [(7.0, 22.0)] * 20
        + [(26.0, 70.0)] * 25
        + [(75.0, 336.0)] * 30
    )
    seq_idx = 0
    for tenant, count in pops:
        for idx in range(count):
            id_hash = deterministic_id_hash(f"{tenant}:established-{idx}")
            lo_h, hi_h = age_buckets_hours[seq_idx % len(age_buckets_hours)]
            seq_idx += 1
            age_hours = rng.uniform(lo_h, hi_h)
            first_seen = base_epoch - timedelta(hours=age_hours)
            last_seen = base_epoch - timedelta(minutes=rng.uniform(1.0, min(60.0, max(2.0, age_hours * 15.0))))
            req_cnt = rng.randint(40, 400) if age_hours >= 24.0 else rng.randint(25, 80)
            succ_cnt = max(20, int(req_cnt * rng.uniform(0.95, 1.0)))
            qual_offset_h = min(age_hours * 0.5, rng.uniform(0.05, 12.0))
            qualified_at = first_seen + timedelta(hours=qual_offset_h)
            prehistory.append(
                IdentityHistory(
                    identity_hash=id_hash,
                    tenant=tenant,
                    first_seen=first_seen,
                    last_seen=last_seen,
                    request_count=req_cnt,
                    success_count=succ_cnt,
                    qualified_at=qualified_at,
                )
            )
            identities.append((tenant, id_hash))

    # 48 attack-free 60s historical windows (6 ticks * λ=1 newcomer/tick = 6 newcomers/window)
    baseline_newcomer_counts = [_poisson(rng, 6.0) for _ in range(48)]
    return prehistory, identities, baseline_newcomer_counts


def generate_timeline(
    name: str,
    seed: int = 42,
    ticks: int = 36,
    tick_sec: int = 10,
    *,
    onset_tick: int = 6,
    base_legit_per_tick: int = 45,
    adversary: Any = None,
    arrival: Sequence[int] | None = None,
) -> TimelineWorkload:
    """Generate a deterministic multi-tick workload with established users, genuine newcomers, and attacks."""
    rng = random.Random(seed)
    if name == "downgrade_scenario":
        # Dedicated scenario where throttle_tenant is the sole candidate action (untrusted_share < 0.30,
        # so quarantine_cohort is not proposed) and historical newcomer request volume yields
        # m_bar / (n_T + m_bar) > delta_U at unmodified thresholds — exercising PARR's downgrade rule.
        prehistory = []
        established = []
        for idx in range(200):
            id_hash = deterministic_id_hash(f"tenant-public:dg-est-{idx}")
            age_hours = rng.uniform(36.0, 240.0)
            first_seen = BASE_EPOCH - timedelta(hours=age_hours)
            req_cnt = rng.randint(50, 200)
            succ_cnt = max(25, int(req_cnt * rng.uniform(0.95, 1.0)))
            prehistory.append(
                IdentityHistory(
                    identity_hash=id_hash,
                    tenant="tenant-public",
                    first_seen=first_seen,
                    last_seen=BASE_EPOCH - timedelta(minutes=rng.uniform(1.0, 30.0)),
                    request_count=req_cnt,
                    success_count=succ_cnt,
                    qualified_at=first_seen + timedelta(hours=2.0),
                )
            )
            established.append(("tenant-public", id_hash))
        # Earlier attack-free 60s windows matching live newcomer_lam=2.0/tick (12/window, q99 ~ 20-21)
        baseline_newcomer_counts = [_poisson(rng, 12.0) for _ in range(48)]
        trusted_legit_ids = {h for _, h in established}
        base_legit_per_tick = 30
    else:
        prehistory, established, baseline_newcomer_counts = _build_legit_prehistory(rng, BASE_EPOCH)
        trusted_legit_ids = {h for _, h in established}
    newcomer_ids: set[str] = set()

    if adversary is not None and hasattr(adversary, "prehistory"):
        adv_hist = adversary.prehistory(BASE_EPOCH - timedelta(days=14), BASE_EPOCH, random.Random(seed ^ 0x1234))
        prehistory.extend(adv_hist)

    states = {
        CloudName.AWS: CloudState(
            ts=BASE_EPOCH,
            cloud=CloudName.AWS,
            p95_ms=115.0,
            error_rate=0.005,
            cold_start_rate=0.03,
            quota_used_pct=12.0,
        ),
        CloudName.GCP: CloudState(
            ts=BASE_EPOCH,
            cloud=CloudName.GCP,
            p95_ms=102.0,
            error_rate=0.004,
            cold_start_rate=0.02,
            quota_used_pct=10.0,
        ),
    }

    if name == "quota_exhaustion":
        states[CloudName.AWS] = CloudState(
            ts=BASE_EPOCH,
            cloud=CloudName.AWS,
            p95_ms=340.0,
            error_rate=0.08,
            cold_start_rate=0.08,
            quota_used_pct=93.5,
            active_concurrency=85,
            max_concurrency=100,
        )
    elif name == "faulty_agent_injection":
        states[CloudName.AWS] = CloudState(
            ts=BASE_EPOCH,
            cloud=CloudName.AWS,
            p95_ms=720.0,
            error_rate=0.18,
            cold_start_rate=0.10,
            quota_used_pct=88.0,
            active_concurrency=92,
            max_concurrency=100,
            healthy=False,
        )

    events_by_tick: list[list[RequestFeature]] = []
    faulty_by_tick: dict[int, list[Intent]] = {}
    newcomer_seq = 0

    def _make_established_event(t_start: datetime, i: int, rpm_low: float, rpm_high: float) -> RequestFeature:
        tenant, id_hash = rng.choice(established)
        ep = rng.choices(["/api/compute", "/api/report", "/health"], weights=[0.55, 0.25, 0.20])[0]
        return RequestFeature(
            request_id=_make_req_id(rng),
            ts=t_start + timedelta(milliseconds=i * 15),
            tenant=tenant,
            endpoint=ep,
            token_age_sec=rng.uniform(7200, 86400 * 14),
            payload_size_bucket=rng.choice(["small", "medium"]),
            rate_bucket="normal" if rpm_high < 80 else "elevated",
            requests_per_min=rng.uniform(rpm_low, rpm_high),
            unique_endpoints_ratio=rng.uniform(0.45, 0.95),
            error_ratio_recent=rng.uniform(0.0, 0.02),
            is_authenticated=True,
            identity_hash=id_hash,
            label="legit",
        )

    def _make_newcomer_event(t_start: datetime, i: int, id_hash: str, rpm_low: float, rpm_high: float) -> RequestFeature:
        ep = rng.choices(["/api/compute", "/api/report", "/health"], weights=[0.60, 0.25, 0.15])[0]
        return RequestFeature(
            request_id=_make_req_id(rng),
            ts=t_start + timedelta(milliseconds=i * 15),
            tenant="tenant-public",
            endpoint=ep,
            # Fresh token age causes legitimacy scorer to penalize newcomers realistically
            token_age_sec=rng.uniform(10.0, 240.0),
            payload_size_bucket=rng.choice(["small", "medium"]),
            rate_bucket="normal" if rpm_high < 80 else "elevated",
            requests_per_min=rng.uniform(rpm_low, rpm_high),
            unique_endpoints_ratio=rng.uniform(0.30, 0.80),
            error_ratio_recent=rng.uniform(0.0, 0.03),
            is_authenticated=True,
            identity_hash=id_hash,
            label="legit",
        )

    def _make_loud_attack_event(t_start: datetime, i: int) -> RequestFeature:
        uid = rng.randint(0, 4)
        return RequestFeature(
            request_id=_make_req_id(rng),
            ts=t_start + timedelta(milliseconds=i * 10),
            tenant="tenant-dow-attacker",
            endpoint="/api/report",
            token_age_sec=rng.uniform(5.0, 160.0),
            payload_size_bucket=rng.choice(["large", "xl"]),
            rate_bucket="extreme",
            requests_per_min=rng.uniform(350.0, 850.0),
            unique_endpoints_ratio=0.05,
            error_ratio_recent=rng.uniform(0.15, 0.40),
            is_authenticated=rng.choice([True, False]),
            identity_hash=deterministic_id_hash(f"attacker:loud-{uid}"),
            label="attack",
        )

    def _make_stealth_attack_event(t_start: datetime, i: int) -> RequestFeature:
        uid = rng.randint(0, 99)
        return RequestFeature(
            request_id=_make_req_id(rng),
            ts=t_start + timedelta(milliseconds=i * 10),
            tenant="tenant-public",
            endpoint="/api/compute",
            token_age_sec=rng.uniform(7200.0, 86400.0 * 7),
            payload_size_bucket="medium",
            rate_bucket="normal",
            requests_per_min=rng.uniform(65.0, 88.0),
            unique_endpoints_ratio=rng.uniform(0.50, 0.90),
            error_ratio_recent=rng.uniform(0.0, 0.02),
            is_authenticated=True,
            identity_hash=deterministic_id_hash(f"attacker:stealth-{seed}-{uid}"),
            label="attack",
        )

    for tick in range(ticks):
        t_start = BASE_EPOCH + timedelta(seconds=tick * tick_sec)
        tick_events: list[RequestFeature] = []

        if arrival is not None and len(arrival) > 0:
            est_n = max(10, int(arrival[tick % len(arrival)]))
        else:
            est_n = base_legit_per_tick

        is_flash_window = 12 <= tick < 24
        if name == "flash_crowd":
            rpm_lo, rpm_hi = (55.0, 115.0)
            est_n = int(est_n * 1.6)
            newcomer_lam = 3.0
        elif name in ("flash_crowd_newcomers", "flash_plus_stealth"):
            rpm_lo, rpm_hi = (40.0, 95.0) if is_flash_window else (15.0, 50.0)
            newcomer_lam = 15.0 if is_flash_window else 1.0
        elif name == "mixed":
            rpm_lo, rpm_hi = (50.0, 110.0)
            newcomer_lam = 2.0
        elif name == "downgrade_scenario":
            rpm_lo, rpm_hi = (15.0, 50.0)
            newcomer_lam = 2.0
        else:
            rpm_lo, rpm_hi = (15.0, 55.0)
            newcomer_lam = 1.0

        for i in range(est_n):
            tick_events.append(_make_established_event(t_start, i, rpm_lo, rpm_hi))

        n_newcomers = _poisson(rng, newcomer_lam)
        for j in range(n_newcomers):
            newcomer_seq += 1
            nid = deterministic_id_hash(f"newcomer:{seed}:{tick}:{newcomer_seq}")
            newcomer_ids.add(nid)
            tick_events.append(_make_newcomer_event(t_start, est_n + j, nid, rpm_lo, rpm_hi))

        # Built-in scenario attacks (when no external adversary object is attached)
        if adversary is None and tick >= onset_tick:
            if name == "denial_of_wallet":
                for k in range(int(est_n * 1.8)):
                    tick_events.append(_make_loud_attack_event(t_start, k))
            elif name == "mixed":
                for k in range(int(est_n * 1.2)):
                    tick_events.append(_make_loud_attack_event(t_start, k))
            elif name == "faulty_agent_injection":
                for k in range(int(est_n * 0.7)):
                    tick_events.append(_make_loud_attack_event(t_start, k))
            elif name == "flash_plus_stealth":
                for k in range(int(est_n * 1.0)):
                    tick_events.append(_make_stealth_attack_event(t_start, k))

        if name == "faulty_agent_injection" and tick == onset_tick:
            faulty_by_tick[tick] = build_faulty_intents(seed=seed, ts=t_start)

        rng.shuffle(tick_events)
        events_by_tick.append(tick_events)

    return TimelineWorkload(
        name=name,
        events_by_tick=events_by_tick,
        onset_tick=onset_tick,
        tick_sec=tick_sec,
        base_epoch=BASE_EPOCH,
        cloud_states=states,
        faulty_by_tick=faulty_by_tick,
        prehistory=prehistory,
        baseline_newcomer_counts=baseline_newcomer_counts,
        newcomer_identities=newcomer_ids,
        trusted_legit_identities=trusted_legit_ids,
        adversary=adversary,
    )
