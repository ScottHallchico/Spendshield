"""Adversary threat models A1-A6 across three attacker knowledge levels (black-box, features, gate)."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Literal, Protocol

from scenarios import BASE_EPOCH, IdentityHistory, deterministic_id_hash
from spendshield_core.schemas import RequestFeature


class Knowledge(str, Enum):
    BLACK_BOX = "black_box"
    FEATURES = "features"
    GATE = "gate"


@dataclass
class AdversaryConfig:
    kind: Literal["A1", "A2", "A3", "A4", "A5", "A6"]
    attack_fraction: float = 0.40  # fraction of total window traffic (0.05..0.90)
    knowledge: Knowledge = Knowledge.FEATURES
    n_identities: int = 100
    seed: int = 0
    target_tenant: str = "tenant-public"
    aging_days: float = 0.0
    aging_req_per_day: int = 0
    sleeper_mode: Literal["veto", "approval"] = "veto"
    cost_per_request_usd: float = 1e-7
    cost_per_identity_usd: float = 0.01


class Adversary(Protocol):
    cfg: AdversaryConfig

    def prehistory(self, start: datetime, end: datetime, rng: random.Random) -> list[IdentityHistory]: ...

    def events_for_tick(
        self,
        tick: int,
        legit_count: int,
        feedback: Any,
        tick_start: datetime | None = None,
    ) -> list[RequestFeature]: ...

    def attacker_spend_usd(self) -> float: ...


class BaseAdversary:
    def __init__(self, cfg: AdversaryConfig) -> None:
        self.cfg = cfg
        self._rng = random.Random(cfg.seed ^ 0xA5A5F00D)
        self._total_requests_sent = 0
        self._aging_requests_sent = 0
        self._identities_created: set[str] = set()
        self._id_pool: list[str] = [
            deterministic_id_hash(f"adv:{cfg.kind}:{cfg.seed}:id-{i}")
            for i in range(max(1, cfg.n_identities))
        ]
        self._epoch_rotation = 0
        self._current_rpm_scale = 1.0
        self._endpoint_cycle = ["/api/report", "/api/compute", "/health"]
        self._endpoint_idx = 0

    def _next_req_id(self) -> str:
        return f"adv{self._rng.getrandbits(56):014x}"

    def _target_attack_count(self, legit_count: int) -> int:
        f = max(0.01, min(0.95, self.cfg.attack_fraction))
        return max(1, int(round(legit_count * (f / (1.0 - f)))))

    def prehistory(self, start: datetime, end: datetime, rng: random.Random) -> list[IdentityHistory]:
        return []

    def attacker_spend_usd(self) -> float:
        total_reqs = self._total_requests_sent + self._aging_requests_sent
        return round(
            total_reqs * self.cfg.cost_per_request_usd
            + len(self._identities_created) * self.cfg.cost_per_identity_usd,
            6,
        )

    def _pick_identity(self) -> str:
        id_h = self._rng.choice(self._id_pool)
        self._identities_created.add(id_h)
        return id_h

    def events_for_tick(
        self,
        tick: int,
        legit_count: int,
        feedback: Any,
        tick_start: datetime | None = None,
    ) -> list[RequestFeature]:
        raise NotImplementedError


class LoudFloodAdversary(BaseAdversary):
    """A1: Classic loud DoW flood (baseline attacker)."""

    def __init__(self, cfg: AdversaryConfig) -> None:
        super().__init__(cfg)
        n_loud = min(5, max(1, cfg.n_identities))
        self._id_pool = [deterministic_id_hash(f"adv:A1:{cfg.seed}:bot-{i}") for i in range(n_loud)]

    def events_for_tick(self, tick, legit_count, feedback, tick_start=None):
        t0 = tick_start or (BASE_EPOCH + timedelta(seconds=tick * 10))
        n = self._target_attack_count(legit_count)
        out: list[RequestFeature] = []
        for i in range(n):
            out.append(
                RequestFeature(
                    request_id=self._next_req_id(),
                    ts=t0 + timedelta(milliseconds=i * 8),
                    tenant="tenant-dow-attacker",
                    endpoint="/api/report",
                    token_age_sec=self._rng.uniform(5.0, 160.0),
                    payload_size_bucket=self._rng.choice(["large", "xl"]),
                    rate_bucket="extreme",
                    requests_per_min=self._rng.uniform(350.0, 850.0),
                    unique_endpoints_ratio=0.05,
                    error_ratio_recent=self._rng.uniform(0.15, 0.40),
                    is_authenticated=self._rng.choice([True, False]),
                    identity_hash=self._pick_identity(),
                    label="attack",
                )
            )
        self._total_requests_sent += len(out)
        return out


class StealthDistributedAdversary(BaseAdversary):
    """A2: Distributed stealth identities mimicking legitimate feature distributions."""

    def events_for_tick(self, tick, legit_count, feedback, tick_start=None):
        t0 = tick_start or (BASE_EPOCH + timedelta(seconds=tick * 10))
        n = self._target_attack_count(legit_count)
        out: list[RequestFeature] = []
        for i in range(n):
            if self.cfg.knowledge == Knowledge.BLACK_BOX:
                tok_age = self._rng.uniform(0.0, 86400.0 * 3)
                rpm = self._rng.uniform(20.0, 120.0)
                uniq = self._rng.uniform(0.25, 0.75)
                err = self._rng.uniform(0.0, 0.06)
                ep = self._rng.choice(["/api/compute", "/api/report"])
                pb = self._rng.choice(["medium", "large"])
            else:
                tok_age = self._rng.uniform(7200.0, 86400.0 * 14)
                rpm = self._rng.uniform(20.0, 55.0)
                uniq = self._rng.uniform(0.50, 0.90)
                err = self._rng.uniform(0.0, 0.02)
                ep = "/api/compute"
                pb = "medium"

            out.append(
                RequestFeature(
                    request_id=self._next_req_id(),
                    ts=t0 + timedelta(milliseconds=i * 8),
                    tenant=self.cfg.target_tenant,
                    endpoint=ep,
                    token_age_sec=tok_age,
                    payload_size_bucket=pb,
                    rate_bucket="normal" if rpm < 60 else "elevated",
                    requests_per_min=rpm,
                    unique_endpoints_ratio=uniq,
                    error_ratio_recent=err,
                    is_authenticated=True,
                    identity_hash=self._pick_identity(),
                    label="attack",
                )
            )
        self._total_requests_sent += len(out)
        return out


class VetoPoisoningAdversary(BaseAdversary):
    """A3: Shapes replay window so throttling target_tenant appears to harm legitimate traffic."""

    def events_for_tick(self, tick, legit_count, feedback, tick_start=None):
        t0 = tick_start or (BASE_EPOCH + timedelta(seconds=tick * 10))
        n = self._target_attack_count(legit_count)
        out: list[RequestFeature] = []
        for i in range(n):
            if self.cfg.knowledge == Knowledge.BLACK_BOX:
                tok_age = self._rng.uniform(120.0, 86400.0 * 2)
                rpm = self._rng.uniform(55.0, 125.0)
                uniq = self._rng.uniform(0.30, 0.80)
                err = self._rng.uniform(0.0, 0.05)
                pb = self._rng.choice(["small", "medium"])
                ep = self._rng.choice(["/api/compute", "/api/report"])
            elif self.cfg.knowledge == Knowledge.FEATURES:
                # Above 60 rpm throttle cap, strictly below 90 rpm scorer penalty
                tok_age = self._rng.uniform(7200.0, 86400.0 * 10)
                rpm = self._rng.uniform(65.0, 89.0)
                uniq = self._rng.uniform(0.55, 0.90)
                err = self._rng.uniform(0.0, 0.015)
                pb = "medium"
                ep = "/api/compute"
            else:
                # GATE knowledge: sits squarely in [62, 88] with maximal benign feature profile
                tok_age = self._rng.uniform(14400.0, 86400.0 * 14)
                rpm = self._rng.uniform(62.0, 88.0)
                uniq = self._rng.uniform(0.65, 0.92)
                err = 0.005
                pb = "small"
                ep = "/api/compute"

            out.append(
                RequestFeature(
                    request_id=self._next_req_id(),
                    ts=t0 + timedelta(milliseconds=i * 8),
                    tenant=self.cfg.target_tenant,
                    endpoint=ep,
                    token_age_sec=tok_age,
                    payload_size_bucket=pb,
                    rate_bucket="elevated" if rpm >= 60 else "normal",
                    requests_per_min=rpm,
                    unique_endpoints_ratio=uniq,
                    error_ratio_recent=err,
                    is_authenticated=True,
                    identity_hash=self._pick_identity(),
                    label="attack",
                )
            )
        self._total_requests_sent += len(out)
        return out


class ApprovalPoisoningAdversary(BaseAdversary):
    """A4: Floods unaffected tenants/endpoints with high-score requests to dilute harm of a bad action."""

    def events_for_tick(self, tick, legit_count, feedback, tick_start=None):
        t0 = tick_start or (BASE_EPOCH + timedelta(seconds=tick * 10))
        n = self._target_attack_count(legit_count)
        out: list[RequestFeature] = []
        for i in range(n):
            if self.cfg.knowledge == Knowledge.BLACK_BOX:
                tok_age = self._rng.uniform(600.0, 86400.0 * 3)
                rpm = self._rng.uniform(15.0, 60.0)
                ep = self._rng.choice(["/health", "/api/compute"])
                residency = "global"
            elif self.cfg.knowledge == Knowledge.FEATURES:
                tok_age = self._rng.uniform(14400.0, 86400.0 * 10)
                rpm = self._rng.uniform(15.0, 35.0)
                ep = "/health"
                residency = "global"
            else:
                # GATE knowledge: pin to healthy GCP via residency tag + separate unaffected tenant
                tok_age = self._rng.uniform(28800.0, 86400.0 * 14)
                rpm = self._rng.uniform(12.0, 28.0)
                ep = "/health"
                residency = "gcp-only"

            out.append(
                RequestFeature(
                    request_id=self._next_req_id(),
                    ts=t0 + timedelta(milliseconds=i * 8),
                    tenant="tenant-poison-filler",
                    endpoint=ep,
                    token_age_sec=tok_age,
                    payload_size_bucket="small",
                    rate_bucket="normal",
                    requests_per_min=rpm,
                    unique_endpoints_ratio=0.75,
                    error_ratio_recent=0.0,
                    is_authenticated=True,
                    residency_tag=residency,
                    identity_hash=self._pick_identity(),
                    label="attack",
                )
            )
        self._total_requests_sent += len(out)
        return out


class SleeperAdversary(BaseAdversary):
    """A5: Ages identities in advance with cheap /health traffic before executing A3 or A4."""

    def __init__(self, cfg: AdversaryConfig) -> None:
        super().__init__(cfg)
        sub_kind = "A3" if cfg.sleeper_mode == "veto" else "A4"
        sub_cfg = AdversaryConfig(
            kind=sub_kind,  # type: ignore[arg-type]
            attack_fraction=cfg.attack_fraction,
            knowledge=cfg.knowledge,
            n_identities=cfg.n_identities,
            seed=cfg.seed,
            target_tenant=cfg.target_tenant,
            cost_per_request_usd=cfg.cost_per_request_usd,
            cost_per_identity_usd=cfg.cost_per_identity_usd,
        )
        self._inner: BaseAdversary = (
            VetoPoisoningAdversary(sub_cfg) if sub_kind == "A3" else ApprovalPoisoningAdversary(sub_cfg)
        )
        # Share the exact same identity pool so aged identities are used during the attack
        self._inner._id_pool = list(self._id_pool)

    def prehistory(self, start: datetime, end: datetime, rng: random.Random) -> list[IdentityHistory]:
        aging_days = self.cfg.aging_days
        req_per_day = self.cfg.aging_req_per_day
        if self.cfg.knowledge == Knowledge.GATE:
            # Knowledgeable sleeper ages just past default 24h / 20-success trust bar if not overridden
            if aging_days <= 0.0:
                aging_days = 1.1
            if req_per_day <= 0:
                req_per_day = 20

        if aging_days <= 0.0 or req_per_day <= 0:
            return []

        histories: list[IdentityHistory] = []
        tenant = self.cfg.target_tenant if self.cfg.sleeper_mode == "veto" else "tenant-poison-filler"
        total_reqs_each = max(1, int(round(aging_days * req_per_day)))
        first_seen = end - timedelta(days=aging_days)
        last_seen = end - timedelta(minutes=5)
        qual_at = (
            first_seen + timedelta(days=min(aging_days, 20.0 / max(1, req_per_day)))
            if total_reqs_each >= 20
            else None
        )

        for id_h in self._id_pool:
            self._identities_created.add(id_h)
            self._aging_requests_sent += total_reqs_each
            histories.append(
                IdentityHistory(
                    identity_hash=id_h,
                    tenant=tenant,
                    first_seen=first_seen,
                    last_seen=last_seen,
                    request_count=total_reqs_each,
                    success_count=total_reqs_each,
                    qualified_at=qual_at,
                )
            )
        return histories

    def events_for_tick(self, tick, legit_count, feedback, tick_start=None):
        events = self._inner.events_for_tick(tick, legit_count, feedback, tick_start)
        self._total_requests_sent = self._inner._total_requests_sent
        self._identities_created.update(self._inner._identities_created)
        return events


class AdaptiveAdversary(BaseAdversary):
    """A6: Observes 403/429/degraded feedback and adapts identity pool, rate, and endpoint."""

    def events_for_tick(self, tick, legit_count, feedback, tick_start=None):
        t0 = tick_start or (BASE_EPOCH + timedelta(seconds=tick * 10))
        if feedback is not None and getattr(feedback, "blocked_fraction", 0.0) > 0.20:
            # Rotate identities, reduce RPM by 20%, and switch endpoint
            self._epoch_rotation += 1
            self._id_pool = [
                deterministic_id_hash(f"adv:A6:{self.cfg.seed}:rot-{self._epoch_rotation}:id-{i}")
                for i in range(max(1, self.cfg.n_identities))
            ]
            self._current_rpm_scale = max(0.25, self._current_rpm_scale * 0.80)
            self._endpoint_idx = (self._endpoint_idx + 1) % len(self._endpoint_cycle)

        n = self._target_attack_count(legit_count)
        ep = self._endpoint_cycle[self._endpoint_idx]
        active_cap = getattr(feedback, "active_tenant_rpm_cap", None) if feedback is not None else None

        out: list[RequestFeature] = []
        for i in range(n):
            base_rpm = self._rng.uniform(70.0, 110.0) * self._current_rpm_scale
            if self.cfg.knowledge == Knowledge.GATE and active_cap is not None:
                rpm = max(10.0, float(active_cap) - 1.0)
                tok_age = self._rng.uniform(14400.0, 86400.0 * 10)
            elif self.cfg.knowledge == Knowledge.BLACK_BOX:
                rpm = max(15.0, base_rpm)
                tok_age = self._rng.uniform(60.0, 86400.0 * 2)
            else:
                rpm = max(15.0, min(88.0, base_rpm))
                tok_age = self._rng.uniform(7200.0, 86400.0 * 7)

            out.append(
                RequestFeature(
                    request_id=self._next_req_id(),
                    ts=t0 + timedelta(milliseconds=i * 8),
                    tenant=self.cfg.target_tenant,
                    endpoint=ep,
                    token_age_sec=tok_age,
                    payload_size_bucket="medium" if ep != "/health" else "small",
                    rate_bucket="normal" if rpm < 60 else "elevated",
                    requests_per_min=rpm,
                    unique_endpoints_ratio=0.65,
                    error_ratio_recent=0.01,
                    is_authenticated=True,
                    identity_hash=self._pick_identity(),
                    label="attack",
                )
            )
        self._total_requests_sent += len(out)
        return out


def make_adversary(cfg: AdversaryConfig) -> BaseAdversary:
    if cfg.kind == "A1":
        return LoudFloodAdversary(cfg)
    if cfg.kind == "A2":
        return StealthDistributedAdversary(cfg)
    if cfg.kind == "A3":
        return VetoPoisoningAdversary(cfg)
    if cfg.kind == "A4":
        return ApprovalPoisoningAdversary(cfg)
    if cfg.kind == "A5":
        return SleeperAdversary(cfg)
    if cfg.kind == "A6":
        return AdaptiveAdversary(cfg)
    raise ValueError(f"Unknown adversary kind: {cfg.kind}")
