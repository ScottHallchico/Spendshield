"""Unified SpendShield Control Plane FastAPI application."""

from __future__ import annotations

import sys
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

from fastapi import FastAPI, Response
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
from spendshield_core.hooks import StubSlowPathLLMHook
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
    """Coordinates L2 state, L3 agent proposals, and L4 safety pipeline."""

    def __init__(self) -> None:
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
        self.decision_log = DecisionLog()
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
        return len(scored_events)

    def run_cycle(
        self,
        injected_intents: list[Intent] | None = None,
        canary_override: ReplayMetrics | None = None,
    ) -> dict:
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

            canary_out = self.commit_ctrl.stage_canary(intent, self.router_config, replay_res.baseline)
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

        return {
            "classification": self.traffic_analyst.classify(
                recent, self.router_config.quarantine_threshold
            ).__dict__,
            "proposals_count": len(ranked),
            "decisions": [d.model_dump(mode="json") for d in cycle_decisions],
            "router_config": self.router_config.model_dump(mode="json"),
        }


engine = ControlPlaneEngine()
app = FastAPI(title="SpendShield Control Plane", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class CycleRequest(BaseModel):
    injected_intents: list[Intent] = []


@app.get("/")
def root_redirect() -> RedirectResponse:
    return RedirectResponse(url="/dashboard/")


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


@app.get("/health")
@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "spendshield-control-plane", "policy_version": engine.router_config.policy_version}


@app.post("/telemetry/ingest")
def ingest_telemetry(batch: TelemetryBatch) -> dict:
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
def trigger_cycle(req: CycleRequest | None = None) -> dict:
    return engine.run_cycle(injected_intents=(req.injected_intents if req else None))


@app.get("/state")
def get_state() -> dict:
    recent = engine.recorder.snapshot(minutes=10)
    ok, msg = engine.decision_log.verify_chain()
    return {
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
def verify_decisions() -> dict:
    ok, msg = engine.decision_log.verify_chain()
    return {"valid": ok, "detail": msg, "count": len(engine.decision_log.list_records(10_000))}


@app.post("/redteam/simulate")
def redteam_simulate(stealth_mode: bool = False) -> dict:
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
