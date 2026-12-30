from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from services.control_plane_app import ControlPlaneEngine, app, engine
from spendshield_core.cloud_adapters import (
    CloudAuditStore,
    CloudConfig,
    DynamoDBFeatureStore,
    DynamoDBTenantStore,
    LiveCloudMetricsFetcher,
    LiveWitnessMeshHook,
)
from spendshield_core.crypto import sha256_hex
from spendshield_core.schemas import (
    ActionType,
    CommitStage,
    DecisionRecord,
    GateResult,
    Intent,
    RequestFeature,
    RiskLevel,
)


def test_dynamodb_tenant_store_verify_and_seed():
    ddb = MagicMock()
    ddb.get_item.return_value = {
        "Item": {
            "key_hash": {"S": sha256_hex("sk-live-test")},
            "tenant": {"S": "tenant-live"},
            "created_at_ms": {"N": "1700000000000"},
            "active": {"BOOL": True},
        }
    }
    store = DynamoDBTenantStore("spendshield-tenants-dev", "ap-southeast-2", ddb_client=ddb)
    res = store.verify_key("sk-live-test")
    assert res is not None
    assert res["valid"] is True
    assert res["tenant"] == "tenant-live"
    assert res["token_age_sec"] > 0

    store.seed_key("sk-new", "tenant-new", created_at_ms=1700000000000)
    ddb.put_item.assert_called_once()


def test_dynamodb_feature_store_writes_ttl_items():
    ddb = MagicMock()
    store = DynamoDBFeatureStore("spendshield-traffic-features-dev", "ap-southeast-2", ddb_client=ddb)
    feat = RequestFeature(
        tenant="tenant-a",
        endpoint="/api/compute",
        token_age_sec=3600,
        payload_size_bucket="small",
        rate_bucket="normal",
        requests_per_min=20,
    )
    count = store.put_features([feat])
    assert count == 1
    ddb.put_item.assert_called_once()


def test_cloud_audit_store_and_witness_hook():
    s3 = MagicMock()
    gcs = MagicMock()
    bucket_mock = MagicMock()
    blob_mock = MagicMock()
    gcs.bucket.return_value = bucket_mock
    bucket_mock.blob.return_value = blob_mock

    store = CloudAuditStore(
        s3_bucket="s3-test-bucket",
        aws_region="ap-southeast-2",
        gcs_bucket="gcs-test-bucket",
        s3_client=s3,
        gcs_client=gcs,
    )
    hook = LiveWitnessMeshHook(store)
    intent = Intent(agent="finops", action=ActionType.SHIFT_WEIGHT.value, risk=RiskLevel.LOW)
    rec = DecisionRecord(
        sequence=1,
        intent=intent,
        gate_result=GateResult(intent_id=intent.intent_id, passed=True),
        commit_stage=CommitStage.PROMOTED,
        outcome="ok",
        prev_hash="0" * 64,
        record_hash="a" * 64,
        signature="sig",
    )
    receipt = hook.anchor_decision(rec)
    assert receipt.mode == "live-cloud"
    assert set(receipt.anchored_clouds) == {"aws-s3", "gcp-gcs"}
    s3.put_object.assert_called_once()
    blob_mock.upload_from_string.assert_called_once()

    # Fault in one cloud must not prevent anchoring in the healthy secondary cloud
    s3.put_object.side_effect = RuntimeError("aws_creds_missing")
    partial_receipt = hook.anchor_decision(rec)
    assert partial_receipt.mode == "live-cloud"
    assert partial_receipt.anchored_clouds == ["gcp-gcs"]


def test_live_cloud_metrics_fetcher_parses_aws_and_gcp():
    cw = MagicMock()
    cw.get_metric_data.return_value = {
        "MetricDataResults": [
            {"Id": "inv", "Values": [100.0]},
            {"Id": "dur", "Values": [80.0]},
            {"Id": "err", "Values": [2.0]},
        ]
    }
    monitoring = MagicMock()
    series = SimpleNamespace(
        metric=SimpleNamespace(labels={"response_code_class": "2xx"}),
        points=[SimpleNamespace(value=SimpleNamespace(int64_value=50, double_value=0.0))],
    )
    monitoring.list_time_series.return_value = [series]

    cfg = CloudConfig(
        mode="live",
        aws_worker_function_name="spendshield-worker-aws-dev",
        gcp_worker_service_name="spendshield-worker-gcp-dev",
        gcp_project_id="spendshield-dev-project",
    )
    fetcher = LiveCloudMetricsFetcher(cfg, cw_client=cw, monitoring_client=monitoring)
    aws_state = fetcher.fetch_aws_state()
    gcp_state = fetcher.fetch_gcp_state()
    assert aws_state is not None and aws_state.p95_ms == 100.0 and aws_state.error_rate == 0.02
    assert gcp_state is not None and gcp_state.error_rate == 0.0


def test_admin_and_internal_auth_enforcement(monkeypatch):
    client = TestClient(app)
    monkeypatch.setenv("SPENDSHIELD_ADMIN_TOKEN", "admin-secret")
    monkeypatch.setenv("SPENDSHIELD_INTERNAL_TOKEN", "internal-secret")

    assert client.get("/auth/status").json()["auth_required"] is True
    assert client.get("/state").status_code == 401
    assert client.get("/state", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/state", headers={"Authorization": "Bearer admin-secret"}).status_code == 200

    assert client.post("/auth/verify-key", json={"api_key": "x"}).status_code == 403
    assert client.post(
        "/auth/verify-key",
        json={"api_key": "x"},
        headers={"x-internal-auth": "internal-secret"},
    ).status_code == 200

    # Router/edge-gateway internal token works for telemetry ingest too
    assert (
        client.post(
            "/telemetry/ingest",
            json={"source": "router", "events": []},
            headers={"x-internal-auth": "internal-secret"},
        ).status_code
        == 200
    )

    # When admin auth is disabled, dashboard telemetry ingest works even if internal token is set
    monkeypatch.delenv("SPENDSHIELD_ADMIN_TOKEN", raising=False)
    assert client.post("/telemetry/ingest", json={"source": "dashboard-sim", "events": []}).status_code == 200


def test_push_config_to_dataplane(monkeypatch):
    monkeypatch.setenv("ROUTER_URL", "http://router.local:8002")
    monkeypatch.setenv("EDGE_GATEWAY_URL", "http://edge.local:8001")
    monkeypatch.setenv("SPENDSHIELD_INTERNAL_TOKEN", "int-tok")

    posted = []

    def fake_post(url, headers=None, json=None, timeout=None):
        posted.append((url, headers, json))
        return SimpleNamespace(status_code=200)

    monkeypatch.setattr("services.control_plane_app.httpx.post", fake_post)
    eng = ControlPlaneEngine(CloudConfig(mode="local"))
    res = eng.push_config_to_dataplane()
    assert res == {"router": True, "edge_gateway": True}
    assert len(posted) == 3
    assert posted[0][0].endswith("/config")
    assert posted[1][0].endswith("/config/trust")
    assert "identity_hashes" in posted[1][2]
    assert posted[2][0].endswith("/config/limits")
    assert posted[0][1]["x-internal-auth"] == "int-tok"
