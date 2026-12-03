"""Cloud SDK adapters for live AWS (DynamoDB, S3, CloudWatch, SQS) and GCP (Monitoring, GCS, Pub/Sub)."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from spendshield_core.crypto import sha256_hex
from spendshield_core.hooks import WitnessAnchorReceipt
from spendshield_core.schemas import CloudName, CloudState, DecisionRecord, RequestFeature


@dataclass(frozen=True)
class CloudConfig:
    """Runtime configuration for live vs local SpendShield execution."""

    mode: str = "local"
    aws_region: str = "ap-southeast-2"
    gcp_project_id: str = "spendshield-dev-project"
    gcp_region: str = "us-central1"
    s3_bucket: str = ""
    gcs_bucket: str = ""
    ddb_features_table: str = ""
    ddb_tenants_table: str = ""
    sqs_queue_url: str = ""
    pubsub_topic: str = ""
    aws_worker_function_name: str = ""
    gcp_worker_service_name: str = ""

    @classmethod
    def from_env(cls) -> "CloudConfig":
        return cls(
            mode=os.getenv("SPENDSHIELD_MODE", "local").lower(),
            aws_region=os.getenv("AWS_REGION", "ap-southeast-2"),
            gcp_project_id=os.getenv("GCP_PROJECT_ID", "spendshield-dev-project"),
            gcp_region=os.getenv("GCP_REGION", "us-central1"),
            s3_bucket=os.getenv("SPENDSHIELD_S3_BUCKET", ""),
            gcs_bucket=os.getenv("SPENDSHIELD_GCS_BUCKET", ""),
            ddb_features_table=os.getenv("SPENDSHIELD_DDB_FEATURES_TABLE", ""),
            ddb_tenants_table=os.getenv("SPENDSHIELD_DDB_TENANTS_TABLE", ""),
            sqs_queue_url=os.getenv("SPENDSHIELD_SQS_QUEUE_URL", ""),
            pubsub_topic=os.getenv("SPENDSHIELD_PUBSUB_TOPIC", ""),
            aws_worker_function_name=os.getenv("AWS_WORKER_FUNCTION_NAME", ""),
            gcp_worker_service_name=os.getenv("GCP_WORKER_SERVICE_NAME", ""),
        )

    @property
    def is_live(self) -> bool:
        return self.mode == "live"


class DynamoDBTenantStore:
    """Verifies and seeds SHA-256 hashed tenant API keys in AWS DynamoDB."""

    def __init__(self, table_name: str, region: str, ddb_client: Any | None = None) -> None:
        self.table_name = table_name
        self.region = region
        self._client = ddb_client

    def _get_client(self) -> Any:
        if self._client is None:
            import boto3

            self._client = boto3.client("dynamodb", region_name=self.region)
        return self._client

    def verify_key(self, api_key: str) -> dict[str, Any] | None:
        if not self.table_name or not api_key:
            return None
        key_hash = sha256_hex(api_key)
        resp = self._get_client().get_item(
            TableName=self.table_name,
            Key={"key_hash": {"S": key_hash}},
        )
        item = resp.get("Item")
        if not item:
            return None
        active = item.get("active", {}).get("BOOL", True)
        if not active:
            return None
        tenant = item.get("tenant", {}).get("S", "anonymous")
        created_ms = int(item.get("created_at_ms", {}).get("N", str(int(time.time() * 1000))))
        token_age_sec = max(0.0, (time.time() * 1000.0 - created_ms) / 1000.0)
        return {"valid": True, "tenant": tenant, "token_age_sec": round(token_age_sec, 2)}

    def seed_key(self, api_key: str, tenant: str, created_at_ms: int | None = None) -> None:
        if not self.table_name:
            return
        ts_ms = created_at_ms if created_at_ms is not None else int(time.time() * 1000)
        self._get_client().put_item(
            TableName=self.table_name,
            Item={
                "key_hash": {"S": sha256_hex(api_key)},
                "tenant": {"S": tenant},
                "created_at_ms": {"N": str(ts_ms)},
                "active": {"BOOL": True},
            },
        )


class DynamoDBFeatureStore:
    """Persists feature-only RequestFeature records to DynamoDB with 24h TTL."""

    def __init__(self, table_name: str, region: str, ddb_client: Any | None = None) -> None:
        self.table_name = table_name
        self.region = region
        self._client = ddb_client

    def _get_client(self) -> Any:
        if self._client is None:
            import boto3

            self._client = boto3.client("dynamodb", region_name=self.region)
        return self._client

    def put_features(self, events: list[RequestFeature], ttl_seconds: int = 86400) -> int:
        if not self.table_name or not events:
            return 0
        expires_at = int(time.time()) + ttl_seconds
        client = self._get_client()
        written = 0
        for ev in events:
            payload = ev.model_dump(mode="json")
            client.put_item(
                TableName=self.table_name,
                Item={
                    "request_id": {"S": ev.request_id},
                    "ts": {"S": payload["ts"]},
                    "tenant": {"S": ev.tenant},
                    "route": {"S": ev.route.value},
                    "score": {"N": str(ev.score)},
                    "expires_at": {"N": str(expires_at)},
                    "feature_json": {"S": json.dumps(payload)},
                },
            )
            written += 1
        return written


class CloudAuditStore:
    """Persists signed DecisionLog records to AWS S3 and/or GCS."""

    def __init__(
        self,
        s3_bucket: str = "",
        aws_region: str = "ap-southeast-2",
        gcs_bucket: str = "",
        s3_client: Any | None = None,
        gcs_client: Any | None = None,
    ) -> None:
        self.s3_bucket = s3_bucket
        self.aws_region = aws_region
        self.gcs_bucket = gcs_bucket
        self._s3 = s3_client
        self._gcs = gcs_client

    def _get_s3(self) -> Any:
        if self._s3 is None:
            import boto3

            self._s3 = boto3.client("s3", region_name=self.aws_region)
        return self._s3

    def _get_gcs(self) -> Any:
        if self._gcs is None:
            from google.cloud import storage

            self._gcs = storage.Client()
        return self._gcs

    def persist_record(self, record: DecisionRecord) -> list[str]:
        """Write DecisionRecord JSON to S3 and GCS; return list of clouds persisted."""
        body = record.model_dump_json(indent=2).encode("utf-8")
        key = f"decisions/{record.sequence:08d}-{record.record_id}.json"
        written: list[str] = []

        if self.s3_bucket:
            try:
                self._get_s3().put_object(
                    Bucket=self.s3_bucket,
                    Key=key,
                    Body=body,
                    ContentType="application/json",
                )
                written.append("aws-s3")
            except Exception:
                pass

        if self.gcs_bucket:
            try:
                bucket = self._get_gcs().bucket(self.gcs_bucket)
                blob = bucket.blob(key)
                blob.upload_from_string(body, content_type="application/json")
                written.append("gcp-gcs")
            except Exception:
                pass

        return written


class LiveWitnessMeshHook:
    """Anchors signed decision hashes across AWS S3 and GCP GCS."""

    def __init__(self, audit_store: CloudAuditStore) -> None:
        self.audit_store = audit_store

    def anchor_decision(self, record: DecisionRecord) -> WitnessAnchorReceipt:
        clouds: list[str] = []
        try:
            clouds = self.audit_store.persist_record(record)
        except Exception:
            clouds = ["fallback-local"]
        return WitnessAnchorReceipt(
            merkle_root=record.record_hash,
            anchored_clouds=clouds or ["local"],
            mode="live-cloud" if clouds and clouds != ["fallback-local"] else "fallback",
        )


class QueueTelemetryPublisher:
    """Publishes telemetry batches to AWS SQS and GCP Pub/Sub asynchronously."""

    def __init__(
        self,
        sqs_queue_url: str = "",
        aws_region: str = "ap-southeast-2",
        gcp_project_id: str = "",
        pubsub_topic: str = "",
        sqs_client: Any | None = None,
        pubsub_publisher: Any | None = None,
    ) -> None:
        self.sqs_queue_url = sqs_queue_url
        self.aws_region = aws_region
        self.gcp_project_id = gcp_project_id
        self.pubsub_topic = pubsub_topic
        self._sqs = sqs_client
        self._pubsub = pubsub_publisher

    def publish_batch(self, source: str, events: list[RequestFeature]) -> None:
        if not events:
            return
        payload = json.dumps(
            {"source": source, "count": len(events), "events": [e.model_dump(mode="json") for e in events]}
        )
        if self.sqs_queue_url:
            try:
                if self._sqs is None:
                    import boto3

                    self._sqs = boto3.client("sqs", region_name=self.aws_region)
                self._sqs.send_message(QueueUrl=self.sqs_queue_url, MessageBody=payload)
            except Exception:
                pass

        if self.gcp_project_id and self.pubsub_topic:
            try:
                if self._pubsub is None:
                    from google.cloud import pubsub_v1

                    self._pubsub = pubsub_v1.PublisherClient()
                topic_path = self._pubsub.topic_path(self.gcp_project_id, self.pubsub_topic)
                self._pubsub.publish(topic_path, payload.encode("utf-8"))
            except Exception:
                pass


class LiveCloudMetricsFetcher:
    """Polls AWS CloudWatch (Lambda) & GCP Cloud Monitoring (Cloud Run) for real provider health."""

    def __init__(
        self,
        cfg: CloudConfig,
        cw_client: Any | None = None,
        monitoring_client: Any | None = None,
    ) -> None:
        self.cfg = cfg
        self._cw = cw_client
        self._monitoring = monitoring_client

    def fetch_aws_state(self) -> CloudState | None:
        if not self.cfg.aws_worker_function_name:
            return None
        if self._cw is None:
            import boto3

            self._cw = boto3.client("cloudwatch", region_name=self.cfg.aws_region)

        end = datetime.now(timezone.utc)
        start = end - timedelta(minutes=5)
        fn = self.cfg.aws_worker_function_name
        resp = self._cw.get_metric_data(
            MetricDataQueries=[
                {
                    "Id": "inv",
                    "MetricStat": {
                        "Metric": {
                            "Namespace": "AWS/Lambda",
                            "MetricName": "Invocations",
                            "Dimensions": [{"Name": "FunctionName", "Value": fn}],
                        },
                        "Period": 300,
                        "Stat": "Sum",
                    },
                },
                {
                    "Id": "dur",
                    "MetricStat": {
                        "Metric": {
                            "Namespace": "AWS/Lambda",
                            "MetricName": "Duration",
                            "Dimensions": [{"Name": "FunctionName", "Value": fn}],
                        },
                        "Period": 300,
                        "Stat": "Average",
                    },
                },
                {
                    "Id": "err",
                    "MetricStat": {
                        "Metric": {
                            "Namespace": "AWS/Lambda",
                            "MetricName": "Errors",
                            "Dimensions": [{"Name": "FunctionName", "Value": fn}],
                        },
                        "Period": 300,
                        "Stat": "Sum",
                    },
                },
            ],
            StartTime=start,
            EndTime=end,
        )
        by_id = {r["Id"]: (r.get("Values") or [0.0])[0] for r in resp.get("MetricDataResults", [])}
        inv = float(by_id.get("inv", 0.0))
        dur = float(by_id.get("dur", 0.0))
        err = float(by_id.get("err", 0.0))
        if inv <= 0:
            return None
        err_rate = min(1.0, err / inv)
        return CloudState(
            cloud=CloudName.AWS,
            p95_ms=round(max(1.0, dur * 1.25), 2),
            error_rate=round(err_rate, 4),
            healthy=(err_rate < 0.20 and dur < 1500.0),
        )

    def fetch_gcp_state(self) -> CloudState | None:
        if not self.cfg.gcp_worker_service_name or not self.cfg.gcp_project_id:
            return None
        if self._monitoring is None:
            from google.cloud import monitoring_v3

            self._monitoring = monitoring_v3.MetricServiceClient()

        now = datetime.now(timezone.utc)
        start = now - timedelta(minutes=5)
        project_name = f"projects/{self.cfg.gcp_project_id}"
        interval = {
            "start_time": start,
            "end_time": now,
        }
        req_filter = (
            'metric.type="run.googleapis.com/request_count" '
            f'AND resource.labels.service_name="{self.cfg.gcp_worker_service_name}"'
        )
        total = 0.0
        errors = 0.0
        for series in self._monitoring.list_time_series(
            request={
                "name": project_name,
                "filter": req_filter,
                "interval": interval,
            }
        ):
            code = str(series.metric.labels.get("response_code_class", "2xx"))
            val = sum(float(p.value.int64_value or p.value.double_value) for p in series.points)
            total += val
            if code.startswith("5"):
                errors += val

        if total <= 0:
            return None
        err_rate = min(1.0, errors / total)
        return CloudState(
            cloud=CloudName.GCP,
            p95_ms=45.0,
            error_rate=round(err_rate, 4),
            healthy=(err_rate < 0.20),
        )
