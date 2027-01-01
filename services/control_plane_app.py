"""Unified SpendShield Control Plane FastAPI application."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import os
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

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
    "services/provenance-ledger",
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
from provenance_ledger import ProvenanceLedger, resolve_identity_hash
from replay_simulator import ReplaySimulator, compute_quarantine_load, quarantine_bucket_id
from replay_simulator.calibration import OnlineRiskCalibrator
from replay_simulator.canary import CanaryEnvironment, split_canary_slice
from replay_simulator.robust import ActiveAction, ParrConfig, RobustReplayGate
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
from spendshield_core.cohorts import match_cohort_rule
from spendshield_core.hooks import StubSlowPathLLMHook, StubWitnessMeshHook
from spendshield_core.policy import load_policy
from spendshield_core.pricing import DEFAULT_PRICING_MODEL
from spendshield_core.schemas import (
    CommitStage,
    GateResult,
    Intent,
    ReplayMetrics,
    ReplayResult,
    RequestFeature,
    RouteTarget,
    RouterConfig,
    TelemetryBatch,
)
from spendshield_core.views import to_observable
from telemetry_collector import TelemetryCollector
from traffic_recorder import TrafficRecorder


class ControlPlaneEngine:
    """Coordinates L2 state, L3 agent proposals, L4 safety pipeline, and live cloud adapters."""

    def __init__(
        self,
        cloud_cfg: CloudConfig | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.cloud_cfg = cloud_cfg or CloudConfig.from_env()
        self._clock = clock or (lambda: datetime.now(timezone.utc))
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
        self.canary_env = CanaryEnvironment(seed=2026, base_pricing=DEFAULT_PRICING_MODEL, policy=self.policy)
        self.commit_ctrl = CommitController(self.policy)

        # Provenance ledger + PARR robust replay gate + Phase 4 online risk calibrator
        rr = self.policy.robust_replay
        ledger_path = os.getenv("SPENDSHIELD_LEDGER_PATH", "")
        if ledger_path and Path(ledger_path).exists():
            self.ledger = ProvenanceLedger.load(ledger_path)
        else:
            self.ledger = ProvenanceLedger(
                trust_min_age_sec=rr.trust_min_age_sec,
                trust_min_successes=rr.trust_min_successes,
            )
            seed_env = os.getenv("SPENDSHIELD_LEDGER_SEED_DEMO", "")
            should_seed = (seed_env == "1") or (not self.cloud_cfg.is_live and seed_env != "0")
            if should_seed:
                self.ledger.seed_demo(now=self._clock())

        oc = rr.online_calibration
        self.calibrator = OnlineRiskCalibrator(
            delta_T=rr.delta_trusted,
            delta_U_init=rr.delta_untrusted,
            target_miscoverage=oc.target_miscoverage,
            step=oc.step,
            delta_U_min=oc.delta_untrusted_min,
            delta_U_max=oc.delta_untrusted_max,
        )
        self.robust_gate = RobustReplayGate(
            self.simulator,
            self.ledger,
            ParrConfig(
                delta_T=rr.delta_trusted,
                delta_U=rr.delta_untrusted,
                min_trusted=rr.min_trusted_requests,
                allow_downgrade=rr.allow_downgrade,
                m_bar_quantile=rr.newcomer_quantile,
                default_m_bar=rr.default_m_bar,
            ),
            calibrator=self.calibrator if oc.enabled else None,
        )
        self._pending_gate_res: GateResult | None = None
        self._pending_replay_res: ReplayResult | None = None
        self._pending_intent: Intent | None = None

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
        self._base_router_config = self.router_config.model_copy(deep=True)
        self._active_actions: list[ActiveAction] = []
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
        trusted_ids: set[str] | None = None,
    ) -> tuple[RequestFeature, int]:
        """Resolve route, latency, status code, and estimated cost under active RouterConfig."""
        cfg = self.router_config
        id_hash = resolve_identity_hash(ev)
        is_trusted = (id_hash in trusted_ids) if trusted_ids is not None else False

        # Cohort-scoped rules take precedence over global score thresholds
        rule = match_cohort_rule(ev, is_trusted, cfg.cohort_rules) if cfg.cohort_rules else None
        forced_quarantine = False
        if rule is not None:
            if rule.mode == "block":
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
            if rule.mode == "throttle":
                cap = rule.max_rpm if rule.max_rpm is not None else 60
                if ev.requests_per_min > cap:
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
            elif rule.mode == "quarantine":
                forced_quarantine = True

        rpm_cap = cfg.tenant_rate_limits_rpm.get(ev.tenant) if rule is None else None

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

        if not forced_quarantine and score < cfg.hard_block_threshold:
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

        if forced_quarantine or score < cfg.quarantine_threshold:
            q_seen += 1
            q_load = compute_quarantine_load(q_seen, cfg.quarantine_max_concurrency)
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
        now = self._clock()
        # Strip any ground-truth label before scoring, routing, or recording
        clean_events = to_observable(batch.events)
        results = self.scorer.score_batch(clean_events)
        window_start = now - timedelta(seconds=self.ledger.window_sec)
        trusted_ids = self.ledger.trusted_set(window_start)

        if batch.source in ("router", "edge-gateway"):
            scored_events = [ev.model_copy(update={"score": r.score}) for ev, r in zip(clean_events, results)]
        else:
            bucket_q_counts: dict[int, int] = {}
            routed_by_idx: list[RequestFeature | None] = [None] * len(clean_events)
            order = sorted(
                range(len(clean_events)),
                key=lambda i: (clean_events[i].ts, clean_events[i].request_id),
            )
            for idx in order:
                ev = clean_events[idx]
                r = results[idx]
                bid = quarantine_bucket_id(ev.ts)
                prev_q = bucket_q_counts.get(bid, 0)
                routed, new_q = self._route_scored_event(ev, r.score, prev_q, 0, trusted_ids=trusted_ids)
                bucket_q_counts[bid] = new_q
                routed_by_idx[idx] = routed
            scored_events = [ev for ev in routed_by_idx if ev is not None]

        # Observe in server-side provenance ledger (ALWAYS overwrites first_seen_age_sec)
        scored_events = self.ledger.observe(scored_events, now=now)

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
            try:
                window_start = self._clock() - timedelta(seconds=self.ledger.window_sec)
                trusted_hashes = sorted(self.ledger.trusted_set(window_start))[:50_000]
                httpx.post(
                    f"{router_url}/config/trust",
                    headers=headers,
                    json={"identity_hashes": trusted_hashes, "version": self.router_config.policy_version},
                    timeout=3.0,
                )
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

    def _finalize_pending_canary(
        self,
        recent: list[RequestFeature],
        states: dict,
        now: datetime,
        canary_override: ReplayMetrics | None = None,
    ) -> dict | None:
        staged_at = self.commit_ctrl.staged_at or now
        obs_window = float(self.policy.staged_commit.observation_window_seconds)
        elapsed = (now - staged_at).total_seconds()
        if canary_override is None and elapsed < obs_window:
            return None

        window_start = now - timedelta(seconds=self.ledger.window_sec)
        trusted_ids = self.ledger.trusted_set(window_start)
        canary_source = "live_override" if canary_override is not None else "live_telemetry"
        control_baseline: ReplayMetrics | None = None
        t_ctrl_sr: float | None = None
        t_can_sr: float | None = None

        if canary_override is not None:
            observed = canary_override
        else:
            since_staged = [e for e in recent if e.ts >= staged_at]
            trusted_since = [e for e in since_staged if resolve_identity_hash(e) in trusted_ids]
            if len(trusted_since) >= 20:
                can_ev, ctl_ev = split_canary_slice(
                    since_staged, self.policy.staged_commit.canary_traffic_pct, salt="live-canary"
                )
                if not can_ev:
                    can_ev = since_staged[: max(1, len(since_staged) // 10)]
                if not ctl_ev:
                    ctl_ev = since_staged
                can_ok = [e for e in can_ev if e.route != RouteTarget.BLOCKED and e.status_code < 400]
                ctl_ok = [e for e in ctl_ev if e.route != RouteTarget.BLOCKED and e.status_code < 400]
                t_can = [e for e in can_ev if resolve_identity_hash(e) in trusted_ids]
                t_ctl = [e for e in ctl_ev if resolve_identity_hash(e) in trusted_ids]
                t_can_sr = (
                    sum(1 for e in t_can if e.route != RouteTarget.BLOCKED and e.status_code < 400) / len(t_can)
                    if t_can
                    else None
                )
                t_ctrl_sr = (
                    sum(1 for e in t_ctl if e.route != RouteTarget.BLOCKED and e.status_code < 400) / len(t_ctl)
                    if t_ctl
                    else None
                )
                can_lats = sorted(e.latency_ms for e in can_ev)
                ctl_lats = sorted(e.latency_ms for e in ctl_ev)
                scale_c = len(since_staged) / max(1, len(can_ev))
                scale_b = len(since_staged) / max(1, len(ctl_ev))
                observed = ReplayMetrics(
                    total_cost_usd=round(sum(e.estimated_cost_usd for e in can_ev) * scale_c, 6),
                    p95_latency_ms=round(can_lats[min(len(can_lats) - 1, int(0.95 * len(can_lats)))], 2) if can_lats else 10.0,
                    legit_success_rate=round(len(can_ok) / max(1, len(can_ev)), 4),
                    attack_cost_usd=0.0,
                    trusted_success_rate=round(t_can_sr, 4) if t_can_sr is not None else None,
                )
                control_baseline = ReplayMetrics(
                    total_cost_usd=round(sum(e.estimated_cost_usd for e in ctl_ev) * scale_b, 6),
                    p95_latency_ms=round(ctl_lats[min(len(ctl_lats) - 1, int(0.95 * len(ctl_lats)))], 2) if ctl_lats else 10.0,
                    legit_success_rate=round(len(ctl_ok) / max(1, len(ctl_ev)), 4),
                    attack_cost_usd=0.0,
                    trusted_success_rate=round(t_ctrl_sr, 4) if t_ctrl_sr is not None else None,
                )
            else:
                canary_source = "simulated_independent"
                sample = since_staged if since_staged else recent
                can_ev, ctl_ev = split_canary_slice(
                    sample, self.policy.staged_commit.canary_traffic_pct, salt="sim-canary"
                )
                obs_det = self.canary_env.observe_detailed(
                    can_ev,
                    ctl_ev,
                    self.commit_ctrl.pending_config,  # type: ignore[arg-type]
                    self.commit_ctrl.rollback_snapshot,  # type: ignore[arg-type]
                    states,
                    trusted=trusted_ids,
                    window_sec=max(10.0, obs_window),
                )
                observed = obs_det.canary_metrics
                control_baseline = obs_det.control_metrics
                t_ctrl_sr = obs_det.trusted_success_control
                t_can_sr = obs_det.trusted_success_canary

        final_out = self.commit_ctrl.evaluate_and_finalize(observed, control_baseline=control_baseline)
        self.router_config = final_out.active_config
        if final_out.stage == CommitStage.PROMOTED and self._pending_intent is not None and self.policy.robust_replay.enabled:
            self._active_actions.append(ActiveAction(intent=self._pending_intent, promoted_at=now))

        if self.policy.robust_replay.online_calibration.enabled and t_ctrl_sr is not None and t_can_sr is not None:
            self.calibrator.update(trusted_success_control=t_ctrl_sr, trusted_success_canary=t_can_sr)

        outcome_str = f"{final_out.reason} (canary_source={canary_source})"
        rec = None
        if self._pending_intent is not None and self._pending_gate_res is not None:
            rec = self.decision_log.append(
                intent=self._pending_intent,
                gate_result=self._pending_gate_res,
                replay_result=self._pending_replay_res,
                commit_stage=final_out.stage,
                outcome=outcome_str,
            )
        self._pending_intent = None
        self._pending_gate_res = None
        self._pending_replay_res = None
        pushed = self.push_config_to_dataplane()
        return {
            "decision": rec,
            "pushed": pushed,
        }

    def run_cycle(
        self,
        injected_intents: list[Intent] | None = None,
        canary_override: ReplayMetrics | None = None,
        now: datetime | None = None,
    ) -> dict:
        self.refresh_live_cloud_metrics()
        cur_now = now or self._clock()
        recent = self.recorder.snapshot(minutes=10, now=cur_now)
        states = self.cloud_monitor.get_states()
        budgets = self.budget.get_cloud_budgets()
        tenant_spend = self.budget.get_tenant_spend()
        cycle_decisions = []
        pushed = {"router": False, "edge_gateway": False}

        # Step 1: If a canary is pending, finalize once observation_window_seconds has elapsed
        if self.commit_ctrl.has_pending():
            fin = self._finalize_pending_canary(recent, states, cur_now, canary_override=canary_override)
            if fin is not None:
                if fin["decision"] is not None:
                    cycle_decisions.append(fin["decision"])
                pushed = fin["pushed"]
            return {
                "classification": self.traffic_analyst.classify(
                    recent, self.router_config.quarantine_threshold
                ).__dict__,
                "proposals_count": 0,
                "decisions": [d.model_dump(mode="json") for d in cycle_decisions],
                "router_config": self.router_config.model_dump(mode="json"),
                "dataplane_push": pushed,
                "canary_pending": self.commit_ctrl.has_pending(),
            }

        window_start = cur_now - timedelta(seconds=self.ledger.window_sec)
        if self.policy.robust_replay.enabled and self._active_actions and recent:
            self._active_actions, self.router_config, recheck_events = self.robust_gate.recheck_active(
                self._active_actions,
                self._base_router_config,
                recent,
                states,
                now=cur_now,
                window_start=window_start,
                window_sec=max(10.0, self.ledger.window_sec),
            )
            if recheck_events:
                pushed = self.push_config_to_dataplane()
        trusted_ids = self.ledger.trusted_set(window_start)
        untrusted_share = (
            sum(1 for e in recent if resolve_identity_hash(e) not in trusted_ids) / len(recent)
            if recent
            else 0.0
        )
        cls = self.traffic_analyst.classify(recent, self.router_config.quarantine_threshold)
        self.ledger.mark_window(window_start, attack_suspected=(cls.regime in ("dow_attack", "mixed")))

        proposals: list[Intent] = []
        proposals.extend(self.traffic_analyst.propose(recent, self.router_config, untrusted_share=untrusted_share))
        proposals.extend(self.finops.propose(budgets, tenant_spend, self.router_config))
        proposals.extend(self.placement.propose(states, self.router_config))
        if injected_intents:
            proposals.extend(injected_intents)

        ranked = self.arbiter.rank(proposals)

        staged_one = False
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

            if self.policy.robust_replay.enabled:
                replay_res = self.robust_gate.evaluate(
                    intent,
                    recent,
                    self.router_config,
                    states,
                    window_start=window_start,
                    window_sec=max(10.0, self.ledger.window_sec),
                )
            else:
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

            if staged_one:
                continue

            eff_intent = (
                intent.model_copy(update={"params": replay_res.final_params})
                if replay_res.final_params is not None
                else intent
            )
            canary_out = self.commit_ctrl.stage_canary(
                eff_intent, self.router_config, replay_res.baseline, staged_at=cur_now
            )
            self.router_config = canary_out.active_config
            self._pending_intent = eff_intent
            self._pending_gate_res = gate_res
            self._pending_replay_res = replay_res
            staged_one = True

            if canary_override is not None:
                fin = self._finalize_pending_canary(recent, states, cur_now, canary_override=canary_override)
                if fin is not None:
                    if fin["decision"] is not None:
                        cycle_decisions.append(fin["decision"])
                    pushed = fin["pushed"]
            else:
                rec = self.decision_log.append(
                    intent=eff_intent,
                    gate_result=gate_res,
                    replay_result=replay_res,
                    commit_stage=CommitStage.CANARY,
                    outcome=canary_out.reason,
                )
                cycle_decisions.append(rec)
                pushed = self.push_config_to_dataplane()

        return {
            "classification": cls.__dict__,
            "proposals_count": len(ranked),
            "decisions": [d.model_dump(mode="json") for d in cycle_decisions],
            "router_config": self.router_config.model_dump(mode="json"),
            "dataplane_push": pushed,
            "canary_pending": self.commit_ctrl.has_pending(),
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
            "provenance": {
                **self.ledger.summary(now=self._clock(), recent_events=recent),
                "calibrator": self.calibrator.summary(),
                "parr_enabled": self.policy.robust_replay.enabled,
                "canary_pending": self.commit_ctrl.has_pending(),
            },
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
        self._base_router_config = self.router_config.model_copy(deep=True)
        self._active_actions = []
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


@app.get("/provenance/summary")
def get_provenance_summary(_auth: None = Depends(_require_admin)) -> dict:
    now = engine._clock()
    recent = engine.recorder.snapshot(minutes=15, now=now)
    return {
        **engine.ledger.summary(now=now, recent_events=recent),
        "calibrator": engine.calibrator.summary(),
        "parr_enabled": engine.policy.robust_replay.enabled,
        "canary_pending": engine.commit_ctrl.has_pending(),
    }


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
