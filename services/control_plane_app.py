"""Unified SpendShield Control Plane FastAPI application."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Ensure workspace service packages are importable regardless of cwd
_ROOT = Path(__file__).resolve().parents[1]
for _sub in (
    "services/shared-py",
    "services/telemetry-collector",
    "services/traffic-recorder",
    "services/legitimacy-scorer",
    "services/cloud-state-monitor",
    "services/budget-controller",
    "services/agents",
    "services/invariant-gate",
    "services/replay-simulator",
    "services/commit-controller",
    "services/decision-log",
):
    _p = str(_ROOT / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from budget_controller import BudgetController
from cloud_state_monitor import CloudStateMonitor
from commit_controller import CommitController
from decision_log import DecisionLog
from invariant_gate import InvariantGate
from legitimacy_scorer import LegitimacyScorer
from replay_simulator import ReplaySimulator
from spendshield_agents import (
    Arbiter,
    FinOpsAgent,
    PlacementAgent,
    RedTeamSandboxAgent,
    TrafficAnalystAgent,
)
from spendshield_core.cloud_adapters import (
    CloudAuditStore,
    CloudConfig,
    DynamoDBFeatureStore,
    DynamoDBTenantStore,
    LiveCloudMetricsFetcher,
    LiveWitnessMeshHook,
    QueueTelemetryPublisher,
)
from spendshield_core.hooks import StubSlowPathLLMHook, StubWitnessMeshHook
from spendshield_core.policy import load_policy
from spendshield_core.pricing import DEFAULT_PRICING_MODEL
from spendshield_core.schemas import (
    CommitStage,
    Intent,
    ReplayMetrics,
    RequestFeature,
    RouteTarget,
    RouterConfig,
    TelemetryBatch,
)
from telemetry_collector import TelemetryCollector
from traffic_recorder import TrafficRecorder


class ControlPlaneEngine:
    """Coordinates L2 state, L3 agent proposals, L4 safety pipeline, and live cloud adapters."""

    def __init__(self, cloud_cfg: CloudConfig | None = None) -> None:
        self.cloud_cfg = cloud_cfg or CloudConfig.from_env()
        self.policy = load_policy()
        self.telemetry = TelemetryCollector()
        self.recorder = TrafficRecorder(window_minutes=15)
        self.scorer = LegitimacyScorer()
        self.cloud_monitor = CloudStateMonitor(DEFAULT_PRICING_MODEL)
        self.budget = BudgetController(
            daily_limit_usd_per_cloud=self.policy.invariants.spend.max_daily_usd_per_cloud,
            pricing=DEFAULT_PRICING_MODEL,
        )
        self.traffic_analyst = TrafficAnalystAgent()
        self.finops = FinOpsAgent()
        self.placement = PlacementAgent()
        self.redteam = RedTeamSandboxAgent()
        self.arbiter = Arbiter(self.policy.arbiter.weights)
        self.gate = InvariantGate(self.policy)
        self.simulator = ReplaySimulator(DEFAULT_PRICING_MODEL, self.policy)
        self.commit_ctrl = CommitController(self.policy)

        # Wire live cloud stores/hooks when running in live mode
        self.tenant_store = (
            DynamoDBTenantStore(self.cloud_cfg.ddb_tenants_table, self.cloud_cfg.aws_region)
            if self.cloud_cfg.is_live and self.cloud_cfg.ddb_tenants_table
            else None
        )
        self.feature_store = (
            DynamoDBFeatureStore(self.cloud_cfg.ddb_features_table, self.cloud_cfg.aws_region)
            if self.cloud_cfg.is_live and self.cloud_cfg.ddb_features_table
            else None
        )
        self.queue_publisher = (
            QueueTelemetryPublisher(
                sqs_queue_url=self.cloud_cfg.sqs_queue_url,
                aws_region=self.cloud_cfg.aws_region,
                gcp_project_id=self.cloud_cfg.gcp_project_id,
                pubsub_topic=self.cloud_cfg.pubsub_topic,
            )
            if self.cloud_cfg.is_live and (self.cloud_cfg.sqs_queue_url or self.cloud_cfg.pubsub_topic)
            else None
        )
        self.metrics_fetcher = (
            LiveCloudMetricsFetcher(self.cloud_cfg) if self.cloud_cfg.is_live else None
        )
        if self.cloud_cfg.is_live and (self.cloud_cfg.s3_bucket or self.cloud_cfg.gcs_bucket):
            audit_store = CloudAuditStore(
                s3_bucket=self.cloud_cfg.s3_bucket,
                aws_region=self.cloud_cfg.aws_region,
                gcs_bucket=self.cloud_cfg.gcs_bucket,
            )
            witness_hook = LiveWitnessMeshHook(audit_store)
        else:
            witness_hook = StubWitnessMeshHook()

        self.decision_log = DecisionLog(witness_hook=witness_hook)
        self.llm_hook = StubSlowPathLLMHook()
        self.router_config = RouterConfig(
            quarantine_threshold=self.policy.invariants.quarantine.min_legitimacy_score_for_normal_route,
            hard_block_threshold=self.policy.invariants.quarantine.hard_block_score_threshold,
            quarantine_max_concurrency=self.policy.invariants.quarantine.max_concurrency,
        )
        self._last_ingest_route_counts: dict[str, int] = {"aws": 0, "gcp": 0, "quarantine": 0, "blocked": 0}

    @staticmethod
    def _deterministic_unit(key: str) -> float:
        digest = hashlib.sha256(key.encode("utf-8")).digest()
        return int.from_bytes(digest[:4], "big") / 4294967296.0

    def _route_scored_event(
        self,
        ev: RequestFeature,
        score: float,
        q_seen: int,
        q_total: int,
    ) -> tuple[RequestFeature, int]:
        """Resolve route, latency, status code, and estimated cost under active RouterConfig."""
        cfg = self.router_config
        rpm_cap = cfg.tenant_rate_limits_rpm.get(ev.tenant)

        if rpm_cap is not None and ev.requests_per_min > rpm_cap:
            return (
                ev.model_copy(
                    update={
                        "score": score,
                        "route": RouteTarget.BLOCKED,
                        "latency_ms": 2.0,
                        "status_code": 429,
                        "estimated_cost_usd": 0.0,
                    }
                ),
                q_seen,
            )

        if score < cfg.hard_block_threshold:
            return (
                ev.model_copy(
                    update={
                        "score": score,
                        "route": RouteTarget.BLOCKED,
                        "latency_ms": 1.5,
                        "status_code": 403,
                        "estimated_cost_usd": 0.0,
                    }
                ),
                q_seen,
            )

        if score < cfg.quarantine_threshold:
            q_seen += 1
            q_load = min(1.5, (q_seen / max(1, q_total)) * 12.0 / max(1, cfg.quarantine_max_concurrency))
            if q_load > 1.0:
                latency_ms = 8.0
                status_code = 429
            else:
                latency_ms = round(
                    DEFAULT_PRICING_MODEL.estimate_latency_ms(
                        "quarantine", ev.endpoint, load_factor=q_load, degraded=True
                    ),
                    1,
                )
                status_code = 200
            cost = DEFAULT_PRICING_MODEL.estimate_request_cost(
                "quarantine", ev.endpoint, duration_ms=latency_ms, degraded=True
            )
            return (
                ev.model_copy(
                    update={
                        "score": score,
                        "route": RouteTarget.QUARANTINE,
                        "latency_ms": latency_ms,
                        "status_code": status_code,
                        "estimated_cost_usd": round(cost, 8),
                    }
                ),
                q_seen,
            )

        residency = (ev.residency_tag or "global").lower()
        if residency in ("eu", "gcp-only"):
            target = RouteTarget.GCP
        elif residency == "aws-only":
            target = RouteTarget.AWS
        else:
            aws_w = cfg.weights.get("aws", 50.0)
            gcp_w = cfg.weights.get("gcp", 50.0)
            aws_share = aws_w / max(0.001, aws_w + gcp_w)
            target = RouteTarget.AWS if self._deterministic_unit(ev.request_id) < aws_share else RouteTarget.GCP

        degraded = ev.endpoint in cfg.degraded_endpoints
        latency_ms = (
            round(ev.latency_ms, 1)
            if ev.latency_ms > 0.0
            else round(
                DEFAULT_PRICING_MODEL.estimate_latency_ms(
                    target.value,
                    ev.endpoint,
                    degraded=degraded,
                    payload_size_bucket=ev.payload_size_bucket,
                ),
                1,
            )
        )
        cost = (
            ev.estimated_cost_usd
            if ev.estimated_cost_usd > 0.0
            else DEFAULT_PRICING_MODEL.estimate_request_cost(
                target.value,
                ev.endpoint,
                duration_ms=latency_ms,
                degraded=degraded,
                payload_size_bucket=ev.payload_size_bucket,
            )
        )
        return (
            ev.model_copy(
                update={
                    "score": score,
                    "route": target,
                    "latency_ms": latency_ms,
                    "status_code": 200 if ev.status_code == 200 else ev.status_code,
                    "estimated_cost_usd": round(cost, 8),
                }
            ),
            q_seen,
        )

    def ingest_batch(self, batch: TelemetryBatch) -> int:
        results = self.scorer.score_batch(batch.events)
        if batch.source in ("router", "edge-gateway"):
            scored_events = [ev.model_copy(update={"score": r.score}) for ev, r in zip(batch.events, results)]
        else:
            cfg = self.router_config
            q_total = sum(
                1 for r in results if cfg.hard_block_threshold <= r.score < cfg.quarantine_threshold
            )
            q_seen = 0
            scored_events = []
            for ev, r in zip(batch.events, results):
                routed, q_seen = self._route_scored_event(ev, r.score, q_seen, q_total)
                scored_events.append(routed)

        counts = {"aws": 0, "gcp": 0, "quarantine": 0, "blocked": 0}
        for ev in scored_events:
            counts[ev.route.value] = counts.get(ev.route.value, 0) + 1
        self._last_ingest_route_counts = counts

        self.telemetry.ingest(TelemetryBatch(source=batch.source, events=scored_events))
        self.recorder.record(scored_events)
        self.cloud_monitor.update_from_events(scored_events)
        self.budget.record_events(scored_events)

        if self.feature_store is not None:
            try:
                self.feature_store.put_features(scored_events)
            except Exception:
                pass
        if self.queue_publisher is not None:
            try:
                self.queue_publisher.publish_batch(batch.source, scored_events)
            except Exception:
                pass
        return len(scored_events)

    def refresh_live_cloud_metrics(self) -> None:
        if self.metrics_fetcher is None:
            return
        try:
            aws_state = self.metrics_fetcher.fetch_aws_state()
            if aws_state is not None:
                self.cloud_monitor.set_state(aws_state)
        except Exception:
            pass
        try:
            gcp_state = self.metrics_fetcher.fetch_gcp_state()
            if gcp_state is not None:
                self.cloud_monitor.set_state(gcp_state)
        except Exception:
            pass

    def push_config_to_dataplane(self) -> dict[str, bool]:
        """Push active RouterConfig to router and tenant RPM limits to edge-gateway."""
        pushed = {"router": False, "edge_gateway": False}
        router_url = os.getenv("ROUTER_URL", "").rstrip("/")
        edge_url = os.getenv("EDGE_GATEWAY_URL", "").rstrip("/")
        if not router_url and not edge_url:
            return pushed

        headers: dict[str, str] = {"content-type": "application/json"}
        internal_tok = os.getenv("SPENDSHIELD_INTERNAL_TOKEN")
        if internal_tok:
            headers["x-internal-auth"] = internal_tok

        if router_url:
            try:
                r = httpx.post(
                    f"{router_url}/config",
                    headers=headers,
                    json={"config": self.router_config.model_dump(mode="json")},
                    timeout=3.0,
                )
                pushed["router"] = r.status_code == 200
            except Exception:
                pass

        if edge_url:
            try:
                r = httpx.post(
                    f"{edge_url}/config/limits",
                    headers=headers,
                    json={"tenant_rate_limits_rpm": self.router_config.tenant_rate_limits_rpm},
                    timeout=3.0,
                )
                pushed["edge_gateway"] = r.status_code == 200
            except Exception:
                pass
        return pushed

    def run_cycle(
        self,
        injected_intents: list[Intent] | None = None,
        canary_override: ReplayMetrics | None = None,
    ) -> dict:
        self.refresh_live_cloud_metrics()
        recent = self.recorder.snapshot(minutes=10)
        states = self.cloud_monitor.get_states()
        budgets = self.budget.get_cloud_budgets()
        tenant_spend = self.budget.get_tenant_spend()

        proposals: list[Intent] = []
        proposals.extend(self.traffic_analyst.propose(recent, self.router_config))
        proposals.extend(self.finops.propose(budgets, tenant_spend, self.router_config))
        proposals.extend(self.placement.propose(states, self.router_config))
        if injected_intents:
            proposals.extend(injected_intents)

        ranked = self.arbiter.rank(proposals)
        cycle_decisions = []

        # Process ranked intents until one is committed or all evaluated
        committed_one = False
        for intent in ranked:
            gate_res = self.gate.evaluate(intent, self.router_config, budgets)
            if not gate_res.passed:
                rec = self.decision_log.append(
                    intent=intent,
                    gate_result=gate_res,
                    replay_result=None,
                    commit_stage=CommitStage.REJECTED,
                    outcome="blocked_by_invariant_gate",
                )
                cycle_decisions.append(rec)
                continue

            replay_res = self.simulator.evaluate(intent, recent, self.router_config, states)
            if not replay_res.passed:
                rec = self.decision_log.append(
                    intent=intent,
                    gate_result=gate_res,
                    replay_result=replay_res,
                    commit_stage=CommitStage.REJECTED,
                    outcome="blocked_by_counterfactual_replay",
                )
                cycle_decisions.append(rec)
                continue

            if committed_one:
                continue

            self.commit_ctrl.stage_canary(intent, self.router_config, replay_res.baseline)
            observed = canary_override or replay_res.proposed
            final_out = self.commit_ctrl.evaluate_and_finalize(observed)
            self.router_config = final_out.active_config

            rec = self.decision_log.append(
                intent=intent,
                gate_result=gate_res,
                replay_result=replay_res,
                commit_stage=final_out.stage,
                outcome=final_out.reason,
            )
            cycle_decisions.append(rec)
            committed_one = True

        pushed = self.push_config_to_dataplane() if committed_one else {"router": False, "edge_gateway": False}

        return {
            "classification": self.traffic_analyst.classify(
                recent, self.router_config.quarantine_threshold
            ).__dict__,
            "proposals_count": len(ranked),
            "decisions": [d.model_dump(mode="json") for d in cycle_decisions],
            "router_config": self.router_config.model_dump(mode="json"),
            "dataplane_push": pushed,
        }

    def get_ops_snapshot(self) -> dict:
        recent = self.recorder.snapshot(minutes=15)
        ok, msg = self.decision_log.verify_chain()
        thr = self.router_config.quarantine_threshold
        hard_thr = self.router_config.hard_block_threshold

        # Route breakdown
        by_route: dict[str, dict] = {
            r: {"count": 0, "latency_sum": 0.0, "cost_usd": 0.0}
            for r in ("aws", "gcp", "quarantine", "blocked")
        }
        by_ep: dict[str, dict] = {}
        by_ten: dict[str, dict] = {}

        for ev in recent:
            cost = ev.estimated_cost_usd
            if cost <= 0.0 and ev.route.value != "blocked":
                cost = DEFAULT_PRICING_MODEL.estimate_request_cost(
                    cloud=ev.route.value,
                    endpoint=ev.endpoint,
                    duration_ms=ev.latency_ms if ev.latency_ms > 0 else None,
                    degraded=(ev.route.value == "quarantine"),
                    payload_size_bucket=ev.payload_size_bucket,
                )
            r_slot = by_route.setdefault(ev.route.value, {"count": 0, "latency_sum": 0.0, "cost_usd": 0.0})
            r_slot["count"] += 1
            r_slot["latency_sum"] += ev.latency_ms
            r_slot["cost_usd"] += cost

            ep = by_ep.setdefault(
                ev.endpoint, {"endpoint": ev.endpoint, "count": 0, "score_sum": 0.0, "latency_sum": 0.0, "cost_usd": 0.0}
            )
            ep["count"] += 1
            ep["score_sum"] += ev.score
            ep["latency_sum"] += ev.latency_ms
            ep["cost_usd"] += cost

            tn = by_ten.setdefault(
                ev.tenant, {"tenant": ev.tenant, "count": 0, "score_sum": 0.0, "max_rpm": 0.0, "cost_usd": 0.0}
            )
            tn["count"] += 1
            tn["score_sum"] += ev.score
            tn["max_rpm"] = max(tn["max_rpm"], ev.requests_per_min)
            tn["cost_usd"] += cost

        route_summary = {
            k: {
                "count": v["count"],
                "avg_latency_ms": round(v["latency_sum"] / v["count"], 1) if v["count"] else 0.0,
                "cost_usd": round(v["cost_usd"], 6),
            }
            for k, v in by_route.items()
        }
        endpoint_rank = sorted(
            [
                {
                    "endpoint": v["endpoint"],
                    "count": v["count"],
                    "avg_score": round(v["score_sum"] / v["count"], 3),
                    "avg_latency_ms": round(v["latency_sum"] / v["count"], 1),
                    "cost_usd": round(v["cost_usd"], 6),
                }
                for v in by_ep.values()
            ],
            key=lambda x: x["count"],
            reverse=True,
        )
        tenant_spend_map = self.budget.get_tenant_spend()
        tenant_rank = sorted(
            [
                {
                    "tenant": v["tenant"],
                    "count": v["count"],
                    "avg_score": round(v["score_sum"] / v["count"], 3),
                    "max_rpm": round(v["max_rpm"], 1),
                    "spend_usd": round(tenant_spend_map.get(v["tenant"], v["cost_usd"]), 6),
                    "throttle_rpm": self.router_config.tenant_rate_limits_rpm.get(v["tenant"]),
                }
                for v in by_ten.values()
            ],
            key=lambda x: (x["spend_usd"], x["count"]),
            reverse=True,
        )

        # Build chronological buckets (max 24 buckets) for ECharts timeline & overview
        timeline: list[dict] = []
        if recent:
            bucket_size = max(1, (len(recent) + 23) // 24)
            for idx in range(0, len(recent), bucket_size):
                chunk = recent[idx : idx + bucket_size]
                legit_cnt = sum(1 for e in chunk if e.score >= thr)
                susp_cnt = sum(1 for e in chunk if hard_thr <= e.score < thr)
                blk_cnt = sum(1 for e in chunk if e.score < hard_thr or e.route.value == "blocked")
                avg_lat = round(sum(e.latency_ms for e in chunk) / len(chunk), 1)
                ts_label = chunk[-1].ts.strftime("%H:%M:%S")
                timeline.append(
                    {
                        "label": f"#{idx + 1} {ts_label}",
                        "short_label": ts_label,
                        "legit": legit_cnt,
                        "suspicious": susp_cnt + blk_cnt,
                        "blocked": blk_cnt,
                        "avg_latency_ms": avg_lat,
                    }
                )

        aws_url = os.getenv("AWS_WORKER_URL", "")
        gcp_url = os.getenv("GCP_WORKER_URL", "")
        return {
            "mode": self.cloud_cfg.mode,
            "router_config": self.router_config.model_dump(mode="json"),
            "cloud_states": {k.value: v.model_dump(mode="json") for k, v in self.cloud_monitor.get_states().items()},
            "budgets": {k.value: v.model_dump(mode="json") for k, v in self.budget.get_cloud_budgets().items()},
            "tenant_spend": tenant_spend_map,
            "recent_event_count": len(recent),
            "classification": self.traffic_analyst.classify(recent, thr).__dict__,
            "decisions": [d.model_dump(mode="json") for d in self.decision_log.list_records(50)],
            "decision_log_integrity": {"valid": ok, "detail": msg},
            "policy": self.policy.model_dump(mode="json"),
            "recent_features": [e.model_dump(mode="json") for e in reversed(recent[-100:])],
            "breakdowns": {
                "by_route": route_summary,
                "by_endpoint": endpoint_rank[:10],
                "by_tenant": tenant_rank[:10],
                "timeline": timeline,
            },
            "dataplane": {
                "aws_target": "lambda-live" if ".lambda-url." in aws_url else "local-fallback",
                "gcp_target": "cloud-run-live" if ".run.app" in gcp_url else "local-fallback",
                "router_configured": bool(os.getenv("ROUTER_URL", "")),
                "edge_configured": bool(os.getenv("EDGE_GATEWAY_URL", "")),
            },
        }

    def reset_defaults(self) -> RouterConfig:
        self.router_config = RouterConfig(
            policy_version=self.router_config.policy_version + 1,
            quarantine_threshold=self.policy.invariants.quarantine.min_legitimacy_score_for_normal_route,
            hard_block_threshold=self.policy.invariants.quarantine.hard_block_score_threshold,
            quarantine_max_concurrency=self.policy.invariants.quarantine.max_concurrency,
        )
        self.push_config_to_dataplane()
        return self.router_config


engine = ControlPlaneEngine()


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    interval = float(os.getenv("SPENDSHIELD_AUTO_CYCLE_SEC", "0") or "0")
    stop_event = asyncio.Event()
    task: asyncio.Task | None = None

    async def _loop() -> None:
        while not stop_event.is_set():
            try:
                await asyncio.sleep(interval)
                if not stop_event.is_set():
                    await asyncio.to_thread(engine.run_cycle)
            except asyncio.CancelledError:
                break
            except Exception:
                pass

    if interval > 0:
        task = asyncio.create_task(_loop())
    try:
        yield
    finally:
        stop_event.set()
        if task is not None:
            task.cancel()


app = FastAPI(title="SpendShield Control Plane", version="0.1.0", lifespan=_lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _require_admin(request: Request) -> None:
    expected = os.getenv("SPENDSHIELD_ADMIN_TOKEN", "")
    if not expected:
        return
    auth = request.headers.get("authorization", "")
    bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    header_tok = request.headers.get("x-admin-token", "")
    candidate = bearer or header_tok
    if not candidate or not hmac.compare_digest(candidate, expected):
        raise HTTPException(status_code=401, detail="unauthorized_admin_token")


def _require_internal(request: Request) -> None:
    expected = os.getenv("SPENDSHIELD_INTERNAL_TOKEN", "")
    if not expected:
        return
    actual = request.headers.get("x-internal-auth", "")
    if not actual or not hmac.compare_digest(actual, expected):
        raise HTTPException(status_code=403, detail="forbidden_internal_auth")


def _require_admin_or_internal(request: Request) -> None:
    admin_expected = os.getenv("SPENDSHIELD_ADMIN_TOKEN", "")
    internal_expected = os.getenv("SPENDSHIELD_INTERNAL_TOKEN", "")
    # When operator admin auth is disabled, dashboard requests to /telemetry/ingest are open
    if not admin_expected:
        return
    auth = request.headers.get("authorization", "")
    bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    admin_candidate = bearer or request.headers.get("x-admin-token", "")
    if admin_candidate and hmac.compare_digest(admin_candidate, admin_expected):
        return
    internal_candidate = request.headers.get("x-internal-auth", "")
    if internal_expected and internal_candidate and hmac.compare_digest(internal_candidate, internal_expected):
        return
    raise HTTPException(status_code=401, detail="unauthorized")


class CycleRequest(BaseModel):
    injected_intents: list[Intent] = []


class VerifyKeyRequest(BaseModel):
    api_key: str


@app.get("/")
def root_landing() -> Response:
    landing_index = _ROOT / "landing" / "index.html"
    if landing_index.exists():
        return FileResponse(str(landing_index))
    return RedirectResponse(url="/dashboard/")


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


@app.get("/health")
@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "spendshield-control-plane",
        "mode": engine.cloud_cfg.mode,
        "policy_version": engine.router_config.policy_version,
    }


@app.get("/auth/status")
def auth_status() -> dict:
    return {"auth_required": bool(os.getenv("SPENDSHIELD_ADMIN_TOKEN", ""))}


@app.post("/auth/verify-key")
def verify_tenant_key(req: VerifyKeyRequest, _auth: None = Depends(_require_internal)) -> dict:
    if engine.tenant_store is not None:
        try:
            res = engine.tenant_store.verify_key(req.api_key)
            if res:
                return res
        except Exception:
            pass
    return {"valid": False}


@app.post("/telemetry/ingest")
def ingest_telemetry(batch: TelemetryBatch, _auth: None = Depends(_require_admin_or_internal)) -> dict:
    count = engine.ingest_batch(batch)
    return {
        "ingested": count,
        "buffer_size": len(engine.recorder),
        "route_counts": dict(engine._last_ingest_route_counts),
    }


@app.post("/score")
def score_feature(feature: RequestFeature) -> dict:
    res = engine.scorer.score_request(feature)
    return {
        "score": res.score,
        "rule_score": res.rule_score,
        "anomaly_score": res.anomaly_score,
        "evidence": res.evidence,
    }


@app.get("/config/router")
def get_router_config() -> RouterConfig:
    return engine.router_config


@app.post("/control-plane/cycle")
def trigger_cycle(req: CycleRequest | None = None, _auth: None = Depends(_require_admin)) -> dict:
    return engine.run_cycle(injected_intents=(req.injected_intents if req else None))


@app.get("/state")
def get_state(_auth: None = Depends(_require_admin)) -> dict:
    recent = engine.recorder.snapshot(minutes=10)
    ok, msg = engine.decision_log.verify_chain()
    return {
        "mode": engine.cloud_cfg.mode,
        "router_config": engine.router_config.model_dump(mode="json"),
        "cloud_states": {k.value: v.model_dump(mode="json") for k, v in engine.cloud_monitor.get_states().items()},
        "budgets": {k.value: v.model_dump(mode="json") for k, v in engine.budget.get_cloud_budgets().items()},
        "tenant_spend": engine.budget.get_tenant_spend(),
        "recent_event_count": len(recent),
        "classification": engine.traffic_analyst.classify(recent, engine.router_config.quarantine_threshold).__dict__,
        "decisions": [d.model_dump(mode="json") for d in engine.decision_log.list_records(25)],
        "decision_log_integrity": {"valid": ok, "detail": msg},
    }


@app.get("/decisions/verify")
def verify_decisions(_auth: None = Depends(_require_admin)) -> dict:
    ok, msg = engine.decision_log.verify_chain()
    return {"valid": ok, "detail": msg, "count": len(engine.decision_log.list_records(10_000))}


@app.get("/ops/snapshot")
def get_ops_snapshot(_auth: None = Depends(_require_admin)) -> dict:
    return engine.get_ops_snapshot()


@app.post("/ops/restore-defaults")
def restore_router_defaults(_auth: None = Depends(_require_admin)) -> dict:
    cfg = engine.reset_defaults()
    return {"restored": True, "router_config": cfg.model_dump(mode="json")}


@app.post("/redteam/simulate")
def redteam_simulate(stealth_mode: bool = False, _auth: None = Depends(_require_admin)) -> dict:
    events = engine.redteam.generate_adversarial_batch(stealth_mode=stealth_mode)
    scored = [e.model_copy(update={"score": engine.scorer.score_request(e).score}) for e in events]
    cls = engine.traffic_analyst.classify(scored, engine.router_config.quarantine_threshold)
    return {
        "generated": len(scored),
        "stealth_mode": stealth_mode,
        "detected_regime": cls.regime,
        "suspicious_ratio": cls.suspicious_ratio,
        "evidence": cls.evidence,
    }


_RESULTS_DIR = _ROOT / "experiments" / "results"
if _RESULTS_DIR.exists():
    app.mount("/experiments/results", StaticFiles(directory=str(_RESULTS_DIR)), name="experiment_results")

_LANDING_DIR = _ROOT / "landing"
if _LANDING_DIR.exists():
    app.mount("/landing", StaticFiles(directory=str(_LANDING_DIR), html=True), name="landing")

_DASHBOARD_DIR = _ROOT / "dashboard"
if _DASHBOARD_DIR.exists():
    app.mount("/dashboard", StaticFiles(directory=str(_DASHBOARD_DIR), html=True), name="dashboard")
