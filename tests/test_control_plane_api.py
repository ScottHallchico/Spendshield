from fastapi.testclient import TestClient

from services.control_plane_app import ControlPlaneEngine, app
from spendshield_core.schemas import ActionType, Intent, RiskLevel


def test_control_plane_api_end_to_end():
    client = TestClient(app)

    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    ah = client.get("/api/health")
    assert ah.status_code == 200

    root = client.get("/", follow_redirects=False)
    assert root.status_code == 200
    assert "SpendShield" in root.text
    assert "/dashboard/" in root.text

    dash = client.get("/dashboard/")
    assert dash.status_code == 200

    # Ingest mixed DoW + legit telemetry
    events = [
        {
            "tenant": "tenant-a",
            "endpoint": "/api/compute",
            "token_age_sec": 36000,
            "payload_size_bucket": "small",
            "rate_bucket": "normal",
            "requests_per_min": 35,
            "unique_endpoints_ratio": 0.7,
            "error_ratio_recent": 0.01,
            "is_authenticated": True,
            "route": "aws",
            "latency_ms": 110.0,
        }
        for _ in range(15)
    ] + [
        {
            "tenant": "tenant-dow",
            "endpoint": "/api/report",
            "token_age_sec": 15,
            "payload_size_bucket": "xl",
            "rate_bucket": "extreme",
            "requests_per_min": 600,
            "unique_endpoints_ratio": 0.05,
            "error_ratio_recent": 0.30,
            "is_authenticated": False,
            "route": "aws",
            "latency_ms": 260.0,
        }
        for _ in range(25)
    ]

    ing = client.post("/telemetry/ingest", json={"source": "pytest", "events": events})
    assert ing.status_code == 200
    assert ing.json()["ingested"] == 40

    # Inject faulty intent + run control-plane cycle
    bad_intent = Intent(
        agent="compromised-agent",
        action=ActionType.DISABLE_CONTROL.value,
        params={"control": "auth"},
        risk=RiskLevel.HIGH,
    )
    cyc = client.post(
        "/control-plane/cycle",
        json={"injected_intents": [bad_intent.model_dump(mode="json")]},
    )
    assert cyc.status_code == 200
    body = cyc.json()
    assert body["classification"]["regime"] in ("dow_attack", "mixed")
    assert any(d["outcome"] == "blocked_by_invariant_gate" for d in body["decisions"])

    # Verify signed decision log
    ver = client.get("/decisions/verify")
    assert ver.status_code == 200
    assert ver.json()["valid"] is True

    # Redteam simulation endpoint
    rt = client.post("/redteam/simulate")
    assert rt.status_code == 200
    assert rt.json()["detected_regime"] in ("dow_attack", "mixed")

    # Gray-zone + severe DoW dashboard simulation routes to quarantine and blocked with non-zero latencies
    sim_dow = client.post(
        "/telemetry/ingest",
        json={
            "source": "dashboard-sim",
            "events": [
                {
                    "tenant": "tenant-dow-attacker",
                    "endpoint": "/api/report",
                    "token_age_sec": 15,
                    "payload_size_bucket": "xl",
                    "rate_bucket": "extreme",
                    "requests_per_min": 540,
                    "unique_endpoints_ratio": 0.05,
                    "error_ratio_recent": 0.30,
                    "is_authenticated": False,
                }
                for _ in range(6)
            ]
            + [
                {
                    "tenant": "tenant-suspicious",
                    "endpoint": "/api/compute",
                    "token_age_sec": 120,
                    "payload_size_bucket": "large",
                    "rate_bucket": "burst",
                    "requests_per_min": 220,
                    "unique_endpoints_ratio": 0.12,
                    "error_ratio_recent": 0.08,
                    "is_authenticated": True,
                }
                for _ in range(4)
            ],
        },
    )
    assert sim_dow.status_code == 200
    rc = sim_dow.json()["route_counts"]
    assert rc["blocked"] == 6
    assert rc["quarantine"] == 4

    # Ops snapshot & restore-defaults endpoints used by the dashboard
    snap = client.get("/ops/snapshot")
    assert snap.status_code == 200
    sdata = snap.json()
    assert "policy" in sdata
    assert "breakdowns" in sdata
    assert "by_route" in sdata["breakdowns"]
    by_route = sdata["breakdowns"]["by_route"]
    assert by_route["blocked"]["count"] >= 6 and by_route["blocked"]["avg_latency_ms"] > 0.0
    assert by_route["quarantine"]["count"] >= 4 and by_route["quarantine"]["avg_latency_ms"] > 0.0
    assert "timeline" in sdata["breakdowns"]
    assert len(sdata["recent_features"]) > 0

    rst = client.post("/ops/restore-defaults")
    assert rst.status_code == 200
    assert rst.json()["restored"] is True


def test_control_plane_two_phase_canary_label_strip_and_provenance():
    from datetime import datetime, timedelta, timezone

    now_box = [datetime(2026, 2, 1, 12, 0, 0, tzinfo=timezone.utc)]
    eng = ControlPlaneEngine(clock=lambda: now_box[0])

    # Ingest events carrying ground-truth labels and spoofed first_seen_age_sec
    batch_events = [
        {
            "tenant": "tenant-a",
            "endpoint": "/api/compute",
            "token_age_sec": 36000,
            "payload_size_bucket": "small",
            "rate_bucket": "normal",
            "requests_per_min": 30,
            "unique_endpoints_ratio": 0.7,
            "error_ratio_recent": 0.01,
            "is_authenticated": True,
            "first_seen_age_sec": 999999999.0,
            "label": "legit",
        }
        for _ in range(35)
    ] + [
        {
            "tenant": "tenant-dow",
            "endpoint": "/api/report",
            "token_age_sec": 15,
            "payload_size_bucket": "xl",
            "rate_bucket": "extreme",
            "requests_per_min": 600,
            "unique_endpoints_ratio": 0.05,
            "error_ratio_recent": 0.30,
            "is_authenticated": False,
            "first_seen_age_sec": 999999999.0,
            "label": "attack",
        }
        for _ in range(25)
    ]
    from spendshield_core.schemas import TelemetryBatch

    eng.ingest_batch(TelemetryBatch(source="pytest", events=batch_events))

    # Labels must be stripped and first_seen_age_sec overwritten server-side
    recorded = eng.recorder.snapshot(minutes=15, now=now_box[0])
    assert all(e.label is None for e in recorded)
    dow_events = [e for e in recorded if e.tenant == "tenant-dow"]
    assert all((e.first_seen_age_sec or 0.0) < 60.0 for e in dow_events)

    # Cycle 1 stages a canary (does NOT self-promote in the same cycle)
    c1 = eng.run_cycle()
    assert c1["canary_pending"] is True
    assert any(d["commit_stage"] == "canary" for d in c1["decisions"])
    assert any(d.get("replay_result") and d["replay_result"].get("robust") is not None for d in c1["decisions"])

    # Advance clock past observation_window_seconds (30s) -> Cycle 2 finalizes canary
    now_box[0] = now_box[0] + timedelta(seconds=35)
    c2 = eng.run_cycle()
    assert c2["canary_pending"] is False
    assert any(d["commit_stage"] in ("promoted", "rolled_back") for d in c2["decisions"])

    # Provenance summary endpoint via TestClient
    client = TestClient(app)
    prov = client.get("/provenance/summary")
    assert prov.status_code == 200
    pdata = prov.json()
    assert "trusted_identities" in pdata
    assert "m_bar" in pdata
    assert "calibrator" in pdata
