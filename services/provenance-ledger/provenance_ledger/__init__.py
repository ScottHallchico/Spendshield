"""Server-side identity provenance ledger for PARR (Provenance-Anchored Robust Replay)."""

from __future__ import annotations

import json
from collections import OrderedDict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from spendshield_core.cohorts import fallback_identity_hash, resolve_identity_hash
from spendshield_core.schemas import RequestFeature, RouteTarget


@dataclass
class IdentityRecord:
    identity_hash: str
    tenant: str
    first_seen: datetime
    last_seen: datetime
    request_count: int
    success_count: int
    qualified_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "identity_hash": self.identity_hash,
            "tenant": self.tenant,
            "first_seen": self.first_seen.isoformat(),
            "last_seen": self.last_seen.isoformat(),
            "request_count": self.request_count,
            "success_count": self.success_count,
            "qualified_at": self.qualified_at.isoformat() if self.qualified_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> IdentityRecord:
        return cls(
            identity_hash=str(data["identity_hash"]),
            tenant=str(data["tenant"]),
            first_seen=datetime.fromisoformat(data["first_seen"]),
            last_seen=datetime.fromisoformat(data["last_seen"]),
            request_count=int(data["request_count"]),
            success_count=int(data["success_count"]),
            qualified_at=datetime.fromisoformat(data["qualified_at"]) if data.get("qualified_at") else None,
        )


class ProvenanceLedger:
    """Tracks server-side first-seen time, request count, and success history per hashed identity."""

    def __init__(
        self,
        trust_min_age_sec: float = 86400.0,
        trust_min_successes: int = 20,
        window_sec: float = 60.0,
        max_identities: int = 200_000,
    ) -> None:
        self.trust_min_age_sec = float(trust_min_age_sec)
        self.trust_min_successes = int(trust_min_successes)
        self.window_sec = float(window_sec)
        self.max_identities = int(max_identities)
        self._records: OrderedDict[str, IdentityRecord] = OrderedDict()
        # Historical per-window newcomer request counts: (window_start_iso, count, attack_suspected)
        self._window_history: deque[tuple[str, int, bool]] = deque(maxlen=2048)
        self._current_window_newcomers: dict[str, set[str]] = {}
        self._current_window_newcomer_requests: dict[str, int] = {}

    def _bucket_key(self, ts: datetime) -> str:
        epoch_sec = int(ts.timestamp())
        bucket = epoch_sec - (epoch_sec % max(1, int(self.window_sec)))
        return str(bucket)

    def _evict_if_needed(self) -> None:
        while len(self._records) > self.max_identities:
            self._records.popitem(last=False)

    def observe(
        self,
        events: Iterable[RequestFeature],
        now: datetime | None = None,
    ) -> list[RequestFeature]:
        """Update server-side history and return events with ``first_seen_age_sec`` overwritten."""
        updated: list[RequestFeature] = []
        for ev in events:
            ts = now or ev.ts
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            id_hash = resolve_identity_hash(ev)
            succeeded = (ev.route != RouteTarget.BLOCKED) and (ev.status_code < 400)

            rec = self._records.get(id_hash)
            if rec is None:
                rec = IdentityRecord(
                    identity_hash=id_hash,
                    tenant=ev.tenant,
                    first_seen=ts,
                    last_seen=ts,
                    request_count=1,
                    success_count=1 if succeeded else 0,
                    qualified_at=ts if (succeeded and self.trust_min_successes <= 1) else None,
                )
                self._records[id_hash] = rec
                self._evict_if_needed()
                # Track newcomer arrival and request volume in its time bucket
                bkey = self._bucket_key(ts)
                self._current_window_newcomers.setdefault(bkey, set()).add(id_hash)
                self._current_window_newcomer_requests[bkey] = (
                    self._current_window_newcomer_requests.get(bkey, 0) + 1
                )
                if len(self._current_window_newcomers) > 64:
                    oldest_key = next(iter(self._current_window_newcomers))
                    self._current_window_newcomers.pop(oldest_key, None)
                    self._current_window_newcomer_requests.pop(oldest_key, None)
            else:
                self._records.move_to_end(id_hash)
                rec.last_seen = max(rec.last_seen, ts)
                rec.request_count += 1
                if succeeded:
                    rec.success_count += 1
                    if rec.qualified_at is None and rec.success_count >= self.trust_min_successes:
                        rec.qualified_at = ts
                # Count requests from identities not yet trusted at this window boundary
                bkey = self._bucket_key(ts)
                if not self.trusted_at(id_hash, ts):
                    self._current_window_newcomer_requests[bkey] = (
                        self._current_window_newcomer_requests.get(bkey, 0) + 1
                    )

            server_age = max(0.0, (ts - rec.first_seen).total_seconds())
            updated.append(
                ev.model_copy(
                    update={
                        "identity_hash": id_hash,
                        "first_seen_age_sec": round(server_age, 2),
                    }
                )
            )
        return updated

    def trusted_at(self, identity_hash: str, window_start: datetime) -> bool:
        """True iff identity was first seen >= min_age before window_start AND qualified before window_start."""
        rec = self._records.get(identity_hash)
        if rec is None:
            return False
        ws = window_start if window_start.tzinfo is not None else window_start.replace(tzinfo=timezone.utc)
        min_first_seen = ws - timedelta(seconds=self.trust_min_age_sec)
        if rec.first_seen > min_first_seen:
            return False
        if rec.qualified_at is None or rec.qualified_at > ws:
            return False
        return True

    def trusted_set(self, window_start: datetime) -> set[str]:
        ws = window_start if window_start.tzinfo is not None else window_start.replace(tzinfo=timezone.utc)
        min_first_seen = ws - timedelta(seconds=self.trust_min_age_sec)
        return {
            k
            for k, rec in self._records.items()
            if rec.first_seen <= min_first_seen
            and rec.qualified_at is not None
            and rec.qualified_at <= ws
        }

    def seed_history(
        self,
        histories: Iterable[Any],
        baseline_newcomer_counts: Iterable[int] | None = None,
    ) -> None:
        """Seed pre-window server-side history (used by experiments and demo startup)."""
        for h in histories:
            fs = h.first_seen if h.first_seen.tzinfo is not None else h.first_seen.replace(tzinfo=timezone.utc)
            ls = h.last_seen if h.last_seen.tzinfo is not None else h.last_seen.replace(tzinfo=timezone.utc)
            qa = getattr(h, "qualified_at", None)
            if qa is not None and qa.tzinfo is None:
                qa = qa.replace(tzinfo=timezone.utc)
            elif qa is None and h.success_count >= self.trust_min_successes:
                qa = fs + timedelta(seconds=min(3600.0, self.trust_min_age_sec * 0.5))

            rec = IdentityRecord(
                identity_hash=h.identity_hash,
                tenant=h.tenant,
                first_seen=fs,
                last_seen=ls,
                request_count=int(h.request_count),
                success_count=int(h.success_count),
                qualified_at=qa,
            )
            self._records[rec.identity_hash] = rec
        self._evict_if_needed()

        if baseline_newcomer_counts is not None:
            for idx, cnt in enumerate(baseline_newcomer_counts):
                self._window_history.append((f"seed-{idx}", int(cnt), False))

    def seed_demo(
        self,
        tenants: Iterable[str] = ("tenant-a", "tenant-b"),
        now: datetime | None = None,
    ) -> None:
        """Seed demo trusted tenants for non-live local/dashboard sessions."""
        ref = now or datetime.now(timezone.utc)
        first_seen = ref - timedelta(days=7)
        qual = ref - timedelta(days=6)
        for tenant in tenants:
            id_hash = fallback_identity_hash(tenant)
            self._records[id_hash] = IdentityRecord(
                identity_hash=id_hash,
                tenant=tenant,
                first_seen=first_seen,
                last_seen=ref - timedelta(minutes=1),
                request_count=200,
                success_count=198,
                qualified_at=qual,
            )
        # Seed nominal attack-free newcomer history so m_bar has a sensible baseline
        for idx in range(24):
            self._window_history.append((f"demo-{idx}", 4 + (idx % 4), False))

    def mark_window(
        self,
        window_start: datetime,
        attack_suspected: bool,
        newcomer_count: int | None = None,
    ) -> None:
        """Record a completed window's newcomer request volume, tagging suspected attacks so m_bar excludes them."""
        ws = window_start if window_start.tzinfo is not None else window_start.replace(tzinfo=timezone.utc)
        bkey = self._bucket_key(ws)
        if newcomer_count is not None:
            cnt = newcomer_count
        else:
            cnt = self._current_window_newcomer_requests.get(bkey, 0)
        self._window_history.append((ws.isoformat(), int(cnt), bool(attack_suspected)))

    def newcomer_quantile(
        self,
        q: float = 0.99,
        min_windows: int = 24,
        default: float = 20.0,
    ) -> float:
        """Forecast upper quantile m_bar of genuine newcomer volume strictly from non-suspected windows."""
        clean_counts = [cnt for _, cnt, suspected in self._window_history if not suspected]
        if len(clean_counts) < min_windows:
            return float(default)
        val = float(np.quantile(np.array(clean_counts, dtype=float), max(0.0, min(1.0, q))))
        return round(max(1.0, val), 2)

    def summary(
        self,
        now: datetime | None = None,
        recent_events: list[RequestFeature] | None = None,
    ) -> dict[str, Any]:
        ref = now or datetime.now(timezone.utc)
        ws = ref - timedelta(seconds=self.window_sec)
        tset = self.trusted_set(ws)
        u_share = 0.0
        if recent_events:
            u_cnt = sum(1 for e in recent_events if resolve_identity_hash(e) not in tset)
            u_share = round(u_cnt / len(recent_events), 4)
        clean_windows = sum(1 for _, _, susp in self._window_history if not susp)
        return {
            "total_identities": len(self._records),
            "trusted_identities": len(tset),
            "untrusted_share_window": u_share,
            "m_bar": self.newcomer_quantile(),
            "clean_windows_observed": clean_windows,
            "trust_min_age_sec": self.trust_min_age_sec,
            "trust_min_successes": self.trust_min_successes,
        }

    def save(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "trust_min_age_sec": self.trust_min_age_sec,
            "trust_min_successes": self.trust_min_successes,
            "window_sec": self.window_sec,
            "max_identities": self.max_identities,
            "records": [rec.to_dict() for rec in self._records.values()],
            "window_history": list(self._window_history),
        }
        p.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> ProvenanceLedger:
        p = Path(path)
        raw = json.loads(p.read_text(encoding="utf-8"))
        ledger = cls(
            trust_min_age_sec=raw.get("trust_min_age_sec", 86400.0),
            trust_min_successes=raw.get("trust_min_successes", 20),
            window_sec=raw.get("window_sec", 60.0),
            max_identities=raw.get("max_identities", 200_000),
        )
        for r in raw.get("records", []):
            rec = IdentityRecord.from_dict(r)
            ledger._records[rec.identity_hash] = rec
        for entry in raw.get("window_history", []):
            ledger._window_history.append((str(entry[0]), int(entry[1]), bool(entry[2])))
        return ledger
