"""Single source of truth for cohort-scoped routing rule matching."""

from __future__ import annotations

from typing import Sequence

from .schemas import CohortRule, RequestFeature


def match_cohort_rule(
    ev: RequestFeature,
    trusted: bool,
    rules: Sequence[CohortRule],
) -> CohortRule | None:
    """Return the first CohortRule matching ``ev`` and its trust cohort, or None."""
    cohort_name = "trusted" if trusted else "untrusted"
    for rule in rules:
        if rule.tenant != "*" and rule.tenant != ev.tenant:
            continue
        if rule.endpoint is not None and rule.endpoint != ev.endpoint:
            continue
        if rule.cohort != "all" and rule.cohort != cohort_name:
            continue
        return rule
    return None
