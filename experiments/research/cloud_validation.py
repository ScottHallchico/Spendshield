"""Phase 5 guarded real-cloud validation harness (replaces synthetic F1 calibration).

Dry-run by default. Refuses to send live traffic unless BOTH ``--live`` and
``--i-own-these-endpoints`` are passed, and hard-enforces ``--max-requests`` and ``--max-usd``
pre-flight caps before emitting any request.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]
for _sub in (
    "services/shared-py",
    "services/legitimacy-scorer",
    "services/replay-simulator",
    "load-lab",
):
    _p = str(_ROOT / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from legitimacy_scorer import LegitimacyScorer
from replay_simulator import ReplaySimulator
from scenarios import generate_scenario
from spendshield_core.pricing import DEFAULT_PRICING_MODEL
from spendshield_core.schemas import ReplayMetrics, RouterConfig
from spendshield_core.views import to_observable


def build_validation_schedule(
    scenario: str = "mixed",
    seed: int = 42,
    max_requests: int = 2000,
) -> tuple[list[dict[str, Any]], ReplayMetrics]:
    """Generate a compact k6 replay schedule and its predicted ReplayMetrics."""
    scale = max(20, min(300, max_requests // 3))
    wl = generate_scenario(scenario, seed=seed, scale=scale)
    obs = to_observable(wl.events)[:max_requests]
    scorer = LegitimacyScorer(use_model=True)
    scored = [e.model_copy(update={"score": s.score}) for e, s in zip(obs, scorer.score_batch(obs))]

    sim = ReplaySimulator(DEFAULT_PRICING_MODEL)
    cfg = RouterConfig()
    predicted = sim.simulate_config(scored, cfg, wl.cloud_states, window_sec=30.0)

    schedule = [
        {
            "request_id": e.request_id,
            "endpoint": e.endpoint,
            "payload_size_bucket": e.payload_size_bucket,
            "residency_tag": e.residency_tag,
            "api_key": "sk-tenant-a-valid" if e.tenant == "tenant-a" else ("sk-tenant-b-valid" if e.tenant == "tenant-b" else "sk-tenant-new"),
        }
        for e in scored
    ]
    return schedule, predicted


def run_cloud_validation(
    *,
    base_url: str,
    scenario: str = "mixed",
    seed: int = 42,
    max_requests: int = 2000,
    max_usd: float = 0.50,
    live: bool = False,
    i_own_these_endpoints: bool = False,
    measured_metrics_json: Path | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    schedule, predicted = build_validation_schedule(scenario=scenario, seed=seed, max_requests=max_requests)

    # Pre-flight safety cap checks
    if len(schedule) > max_requests:
        raise ValueError(f"Schedule length {len(schedule)} exceeds --max-requests={max_requests}")
    # Conservative upper bound (10x predicted cost) to protect cloud budget
    conservative_est_usd = round(predicted.total_cost_usd * 10.0, 6)
    if conservative_est_usd > max_usd:
        raise ValueError(
            f"Conservative pre-flight cost estimate ${conservative_est_usd:.6f} exceeds --max-usd=${max_usd:.2f}"
        )

    target_dir = out_dir or (_ROOT / "experiments" / "results" / "research")
    target_dir.mkdir(parents=True, exist_ok=True)
    schedule_path = target_dir / "cloud_validation_schedule.json"
    schedule_path.write_text(json.dumps(schedule, indent=2), encoding="utf-8")

    result: dict[str, Any] = {
        "mode": "dry_run" if not live else "live",
        "base_url": base_url,
        "scenario": scenario,
        "seed": seed,
        "scheduled_requests": len(schedule),
        "max_requests_cap": max_requests,
        "max_usd_cap": max_usd,
        "predicted": predicted.model_dump(mode="json"),
        "conservative_preflight_usd": conservative_est_usd,
        "schedule_path": str(schedule_path),
        "k6_command": f"EDGE_URL={base_url} SCHEDULE_JSON={schedule_path} k6 run load-lab/k6_load_test.js",
        "calibration_report": None,
    }

    if measured_metrics_json is not None and measured_metrics_json.exists():
        measured = ReplayMetrics.model_validate(json.loads(measured_metrics_json.read_text(encoding="utf-8")))
        cal = ReplaySimulator.calibrate([(predicted, measured)])
        result["calibration_report"] = {
            "cost_mape_pct": cal.cost_mape_pct,
            "p95_latency_mape_pct": cal.p95_latency_mape_pct,
            "success_rate_abs_err": cal.success_rate_abs_err,
            "sample_runs": cal.sample_runs,
        }

    if live:
        if not i_own_these_endpoints:
            raise RuntimeError(
                "Refusing to run live cloud validation without explicit --i-own-these-endpoints confirmation."
            )
        env_cmd = [
            "k6",
            "run",
            "-e",
            f"EDGE_URL={base_url}",
            "-e",
            f"SCHEDULE_JSON={schedule_path}",
            str(_ROOT / "load-lab" / "k6_load_test.js"),
        ]
        proc = subprocess.run(env_cmd, capture_output=True, text=True, check=False)
        result["k6_exit_code"] = proc.returncode
        result["k6_stdout_tail"] = proc.stdout[-1500:]
        result["k6_stderr_tail"] = proc.stderr[-1500:]

    plan_path = target_dir / "cloud_validation_plan.json"
    plan_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Guarded real-cloud validation harness (dry-run by default)")
    parser.add_argument("--base-url", default="http://localhost:8001")
    parser.add_argument("--scenario", default="mixed")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-requests", type=int, default=2000)
    parser.add_argument("--max-usd", type=float, default=0.50)
    parser.add_argument("--dry-run", action="store_true", default=True)
    parser.add_argument("--live", action="store_true", default=False)
    parser.add_argument("--i-own-these-endpoints", action="store_true", default=False)
    parser.add_argument("--measured-json", type=Path, default=None)
    args = parser.parse_args()

    run_cloud_validation(
        base_url=args.base_url,
        scenario=args.scenario,
        seed=args.seed,
        max_requests=args.max_requests,
        max_usd=args.max_usd,
        live=args.live,
        i_own_these_endpoints=args.i_own_these_endpoints,
        measured_metrics_json=args.measured_json,
    )


if __name__ == "__main__":
    main()
