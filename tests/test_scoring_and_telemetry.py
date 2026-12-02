from datetime import datetime, timedelta, timezone

from budget_controller import BudgetController
from cloud_state_monitor import CloudStateMonitor
from legitimacy_scorer import LegitimacyScorer
from spendshield_core.schemas import CloudName, RequestFeature, RouteTarget, TelemetryBatch
from telemetry_collector import TelemetryCollector
from traffic_recorder import TrafficRecorder


def test_legitimacy_scorer_separates_flash_crowd_from_dow_attack():
    scorer = LegitimacyScorer(use_model=True)

    flash_legit = RequestFeature(
        tenant="tenant-a",
        endpoint="/api/compute",
        token_age_sec=86400,
        payload_size_bucket="small",
        rate_bucket="elevated",
        requests_per_min=75,
        unique_endpoints_ratio=0.75,
        error_ratio_recent=0.01,
        is_authenticated=True,
    )
    dow_attack = RequestFeature(
        tenant="tenant-bot",
        endpoint="/api/report",
        token_age_sec=20,
        payload_size_bucket="xl",
        rate_bucket="extreme",
        requests_per_min=550,
        unique_endpoints_ratio=0.05,
        error_ratio_recent=0.30,
        is_authenticated=False,
    )

    gray_burst = RequestFeature(
        tenant="tenant-suspicious",
        endpoint="/api/compute",
        token_age_sec=120,
        payload_size_bucket="large",
        rate_bucket="burst",
        requests_per_min=220,
        unique_endpoints_ratio=0.12,
        error_ratio_recent=0.08,
        is_authenticated=True,
    )

    legit_res = scorer.score_request(flash_legit)
    att_res = scorer.score_request(dow_attack)
    gray_res = scorer.score_request(gray_burst)

    assert legit_res.score >= 0.65
    assert att_res.score < 0.15
    assert 0.15 <= gray_res.score < 0.45
    assert "unauthenticated_request" in att_res.evidence
    assert "isolation_forest_outlier" in att_res.evidence


def test_telemetry_recorder_pruning_and_state_monitors():
    collector = TelemetryCollector()
    recorder = TrafficRecorder(window_minutes=10)
    collector.subscribe(recorder.record)

    now = datetime.now(timezone.utc)
    old_ev = RequestFeature(
        ts=now - timedelta(minutes=25),
        tenant="tenant-a",
        endpoint="/api/compute",
        token_age_sec=7200,
        payload_size_bucket="small",
        rate_bucket="low",
        requests_per_min=10,
        route=RouteTarget.AWS,
        latency_ms=95.0,
    )
    fresh_ev = RequestFeature(
        ts=now,
        tenant="tenant-b",
        endpoint="/api/report",
        token_age_sec=7200,
        payload_size_bucket="medium",
        rate_bucket="normal",
        requests_per_min=30,
        route=RouteTarget.GCP,
        latency_ms=210.0,
    )

    collector.ingest(TelemetryBatch(source="test", events=[old_ev, fresh_ev]))
    assert len(recorder.snapshot(now=now)) == 1

    csm = CloudStateMonitor()
    states = csm.update_from_events([fresh_ev])
    assert states[CloudName.GCP].p95_ms == 210.0

    bc = BudgetController(daily_limit_usd_per_cloud=2.0)
    bc.record_events([fresh_ev])
    budgets = bc.get_cloud_budgets()
    assert budgets[CloudName.GCP].spend_usd > 0.0
