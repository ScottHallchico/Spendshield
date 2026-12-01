"""Traffic recorder service: rolling TTL buffer of request features for counterfactual replay."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone

from spendshield_core.schemas import RequestFeature


class TrafficRecorder:
    """Rolling N-minute window of feature-only traffic records (DynamoDB/Firestore TTL equivalent)."""

    def __init__(self, window_minutes: int = 15, max_records: int = 20_000) -> None:
        self.window = timedelta(minutes=window_minutes)
        self._records: deque[RequestFeature] = deque(maxlen=max_records)

    def record(self, events: list[RequestFeature]) -> int:
        self._records.extend(events)
        self.prune()
        return len(events)

    def prune(self, now: datetime | None = None) -> int:
        cutoff = (now or datetime.now(timezone.utc)) - self.window
        removed = 0
        while self._records and self._records[0].ts < cutoff:
            self._records.popleft()
            removed += 1
        return removed

    def snapshot(self, minutes: int | None = None, now: datetime | None = None) -> list[RequestFeature]:
        self.prune(now)
        if minutes is None:
            return list(self._records)
        cutoff = (now or datetime.now(timezone.utc)) - timedelta(minutes=minutes)
        return [r for r in self._records if r.ts >= cutoff]

    def __len__(self) -> int:
        return len(self._records)
