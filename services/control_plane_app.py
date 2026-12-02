"""Unified SpendShield Control Plane FastAPI application."""

from __future__ import annotations

import asyncio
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
from fastapi.responses import RedirectResponse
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

    def ingest_batch(self, batch: TelemetryBatch) -> int:
        results = self.scorer.score_batch(batch.events)
        scored_events = [ev.model_copy(update={"score": r.score}) for ev, r in zip(batch.events, results)]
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
def root_redirect() -> RedirectResponse:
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
    return {"ingested": count, "buffer_size": len(engine.recorder)}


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

_DASHBOARD_DIR = _ROOT / "dashboard"
if _DASHBOARD_DIR.exists():
    app.mount("/dashboard", StaticFiles(directory=str(_DASHBOARD_DIR), html=True), name="dashboard")
