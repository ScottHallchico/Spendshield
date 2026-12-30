"""Unit tests for ProvenanceLedger (Phase 3)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance_ledger import ProvenanceLedger
from spendshield_core.schemas import RequestFeature, RouteTarget


def _ev(
    id_hash: str,
    ts: datetime,
    *,
    tenant: str = "tenant-a",
    route: RouteTarget = RouteTarget.AWS,
    status_code: int = 200,
    spoof_age: float | None = None,
) -> RequestFeature:
    return RequestFeature(
        ts=ts,
        tenant=tenant,
        endpoint="/api/compute",
        token_age_sec=100.0,
        payload_size_bucket="small",
        rate_bucket="normal",
        requests_per_min=20.0,
        identity_hash=id_hash,
        first_seen_age_sec=spoof_age,
        route=route,
        status_code=status_code,
    )


def test_ledger_requires_both_age_and_successes_and_overwrites_client_age():
    t0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    ledger = ProvenanceLedger(trust_min_age_sec=3600.0, trust_min_successes=5)

    # Client tries to spoof first_seen_age_sec=1e9 -> MUST be overwritten server-side to 0.0
    out = ledger.observe([_ev("id-1", t0, spoof_age=1e9)], now=t0)
    assert out[0].first_seen_age_sec == 0.0

    # 4 more successes at t0 + 10m -> qualified_at set, but age < 3600s at t0 + 20m
    for i in range(1, 5):
        ledger.observe([_ev("id-1", t0 + timedelta(minutes=i))], now=t0 + timedelta(minutes=i))

    assert ledger.trusted_at("id-1", t0 + timedelta(minutes=30)) is False
    # After 3600s since first_seen, identity is trusted
    assert ledger.trusted_at("id-1", t0 + timedelta(seconds=3601)) is True

    # Identity with age >= 3600s but only 3 successes (and 5 blocked) is NOT trusted
    ledger.observe([_ev("id-2", t0)], now=t0)
    for i in range(2):
        ledger.observe([_ev("id-2", t0 + timedelta(minutes=i + 1))], now=t0 + timedelta(minutes=i + 1))
    for i in range(5):
        ledger.observe(
            [_ev("id-2", t0 + timedelta(minutes=10 + i), route=RouteTarget.BLOCKED, status_code=403)],
            now=t0 + timedelta(minutes=10 + i),
        )
    assert ledger.trusted_at("id-2", t0 + timedelta(hours=2)) is False


def test_ledger_m_bar_excludes_suspected_windows_and_persists(tmp_path: Path):
    t0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    ledger = ProvenanceLedger()

    # Fewer than 24 clean windows -> falls back to default=20.0
    for i in range(10):
        ledger.mark_window(t0 + timedelta(minutes=i), attack_suspected=False, newcomer_count=5)
    assert ledger.newcomer_quantile(q=0.99, min_windows=24, default=20.0) == 20.0

    # Add 20 more clean windows (total 30 clean with counts 4..10) + 10 suspected attack windows with 500 newcomers
    for i in range(10, 30):
        ledger.mark_window(t0 + timedelta(minutes=i), attack_suspected=False, newcomer_count=4 + (i % 7))
    for i in range(30, 40):
        ledger.mark_window(t0 + timedelta(minutes=i), attack_suspected=True, newcomer_count=500)

    m_bar = ledger.newcomer_quantile(q=0.99, min_windows=24, default=20.0)
    assert m_bar <= 10.0  # Attack windows of 500 MUST be excluded!

    save_path = tmp_path / "ledger.json"
    ledger.save(save_path)
    loaded = ProvenanceLedger.load(save_path)
    assert loaded.newcomer_quantile(q=0.99, min_windows=24, default=20.0) == m_bar
