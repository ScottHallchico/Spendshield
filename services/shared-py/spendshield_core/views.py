"""Observable vs. oracle traffic views to enforce label isolation in decision code."""

from __future__ import annotations

from typing import Iterable

from .schemas import RequestFeature


def to_observable(events: Iterable[RequestFeature]) -> list[RequestFeature]:
    """Strip ground-truth labels so decision code can never inspect them."""
    out: list[RequestFeature] = []
    for ev in events:
        if ev.label is not None:
            out.append(ev.model_copy(update={"label": None}))
        else:
            out.append(ev)
    return out


def oracle_labels(events: Iterable[RequestFeature]) -> dict[str, str]:
    """Extract ground-truth labels keyed by request_id for offline evaluation only."""
    return {ev.request_id: ev.label for ev in events if ev.label is not None}
