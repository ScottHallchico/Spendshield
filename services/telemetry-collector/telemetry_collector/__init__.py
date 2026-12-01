"""Telemetry collector service: validates and fans out feature-only events."""

from __future__ import annotations

from collections import deque
from typing import Callable

from spendshield_core.schemas import RequestFeature, TelemetryBatch


class TelemetryCollector:
    """In-memory / SQS-PubSub-compatible feature telemetry ingestor (never stores payloads)."""

    def __init__(self, max_recent: int = 5000) -> None:
        self._buffer: deque[RequestFeature] = deque(maxlen=max_recent)
        self._subscribers: list[Callable[[list[RequestFeature]], None]] = []
        self.total_ingested: int = 0

    def subscribe(self, fn: Callable[[list[RequestFeature]], None]) -> None:
        self._subscribers.append(fn)

    def ingest(self, batch: TelemetryBatch) -> int:
        if not batch.events:
            return 0
        self._buffer.extend(batch.events)
        self.total_ingested += len(batch.events)
        for sub in self._subscribers:
            sub(batch.events)
        return len(batch.events)

    def recent(self, limit: int = 100) -> list[RequestFeature]:
        if limit <= 0:
            return []
        return list(self._buffer)[-limit:]
