"""Single source of truth for cohort-scoped routing rule matching and identity hashing."""

from __future__ import annotations

import hashlib
from typing import Sequence

from .schemas import CohortRule, RequestFeature


def fallback_identity_hash(tenant: str) -> str:
    """Deterministic fallback identity hash when edge-gateway did not attach identity_hash."""
    digest = hashlib.sha256(tenant.encode("utf-8")).hexdigest()[:16]
    return f"tenant:{digest}"


def resolve_identity_hash(ev: RequestFeature) -> str:
    """Return the server-stamped identity hash, or the deterministic tenant fallback."""
    return ev.identity_hash if ev.identity_hash else fallback_identity_hash(ev.tenant)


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
