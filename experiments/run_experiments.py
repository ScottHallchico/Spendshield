"""Run SpendShield time-stepped evaluation across 4 baselines and 6 scenarios (deterministic, label-free)."""

from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path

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
    "load-lab",
    "experiments",
):
    _p = str(_ROOT / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from timeloop import TickOracleRecord, run_episode

SCENARIOS = [
    "normal_load",
    "flash_crowd",
    "denial_of_wallet",
    "mixed",
    "quota_exhaustion",
    "faulty_agent_injection",
]
BASELINES = [
    "plain_autoscaler",
    "rules_only",
    "agents_gate_only",
    "full_pipeline",
]
RUNS_PER_SCENARIO = 10
EPISODE_TICKS = 24


def _simulate_baseline_run(
    baseline: str,
    scenario_name: str,
    seed: int,
    *,
    ticks: int = EPISODE_TICKS,
    plain_reference: list[TickOracleRecord] | None = None,
) -> tuple[dict, list[TickOracleRecord]]:
    ep = run_episode(
        scenario_name,
        baseline,
        seed,
        ticks=ticks,
        plain_reference=plain_reference,
    )
    row = {
        "baseline": baseline,
        "scenario": scenario_name,
        "seed": seed,
        "total_cost_usd": ep.total_cost_usd,
        "attack_cost_usd": ep.attack_cost_usd,
        "p95_latency_ms": ep.p95_latency_ms,
        "legit_success_rate": ep.legit_success_rate,
        "trusted_legit_success_rate": ep.trusted_legit_success_rate,
        "newcomer_legit_success_rate": ep.newcomer_legit_success_rate if ep.newcomer_legit_success_rate is not None else "",
        "harmful_injected": ep.harmful_injected,
        "harmful_blocked_gate": ep.harmful_blocked_gate,
        "harmful_blocked_replay": ep.harmful_blocked_replay,
        "harmful_rolled_back": ep.harmful_rolled_back,
        "harmful_blocked_total": ep.harmful_blocked_total,
        "rolled_back": ep.rolled_back,
        "promoted": ep.promoted,
        "ttm_sec": ep.ttm_sec,
        "ttm_censored": ep.ttm_censored,
    }
    return row, ep.per_tick


def main(out_dir: Path | None = None) -> dict:
    target_dir = out_dir or (_ROOT / "experiments" / "results")
    target_dir.mkdir(parents=True, exist_ok=True)

    all_runs: list[dict] = []
    for scenario in SCENARIOS:
        for run_idx in range(RUNS_PER_SCENARIO):
            seed = 1000 + run_idx * 17
            plain_row, plain_ticks = _simulate_baseline_run("plain_autoscaler", scenario, seed)
            all_runs.append(plain_row)
            for baseline in BASELINES:
                if baseline == "plain_autoscaler":
                    continue
                row, _ = _simulate_baseline_run(baseline, scenario, seed, plain_reference=plain_ticks)
                all_runs.append(row)

    summary_table: dict[str, dict] = {}
    for baseline in BASELINES:
        b_runs = [r for r in all_runs if r["baseline"] == baseline]
        dow_runs = [r for r in b_runs if r["scenario"] in ("denial_of_wallet", "mixed")]
        fault_runs = [r for r in b_runs if r["scenario"] == "faulty_agent_injection"]
        inj_total = sum(r["harmful_injected"] for r in fault_runs)
        blk_total = sum(r["harmful_blocked_total"] for r in fault_runs)
        rb_total = sum(r["rolled_back"] for r in b_runs)
        dow_ttm = [r["ttm_sec"] for r in dow_runs if not r["ttm_censored"]]

        summary_table[baseline] = {
            "avg_cost_usd": round(statistics.mean(r["total_cost_usd"] for r in b_runs), 5),
            "dow_avg_cost_usd": round(statistics.mean(r["total_cost_usd"] for r in dow_runs), 5),
            "avg_p95_ms": round(statistics.mean(r["p95_latency_ms"] for r in b_runs), 2),
            "avg_legit_success_rate": round(statistics.mean(r["legit_success_rate"] for r in b_runs), 4),
            "harmful_actions_blocked_pct": round((blk_total / inj_total) * 100.0, 2) if inj_total else 0.0,
            "harmful_injected_n": inj_total,
            "harmful_blocked_n": blk_total,
            "rolled_back_total": rb_total,
            "avg_ttm_sec": round(statistics.mean(dow_ttm), 2) if dow_ttm else None,
        }

    plain_dow_cost = summary_table["plain_autoscaler"]["dow_avg_cost_usd"]
    rules_dow_cost = summary_table["rules_only"]["dow_avg_cost_usd"]
    full_dow_cost = summary_table["full_pipeline"]["dow_avg_cost_usd"]

    rules_vs_plain_pct = round(((plain_dow_cost - rules_dow_cost) / max(1e-9, plain_dow_cost)) * 100.0, 2)
    full_vs_plain_pct = round(((plain_dow_cost - full_dow_cost) / max(1e-9, plain_dow_cost)) * 100.0, 2)
    full_vs_rules_pct = round(((rules_dow_cost - full_dow_cost) / max(1e-9, rules_dow_cost)) * 100.0, 2)

    fault_n = summary_table["full_pipeline"]["harmful_injected_n"]

    payload = {
        "runs_total": len(all_runs),
        "runs_per_scenario": RUNS_PER_SCENARIO,
        "ticks_per_episode": EPISODE_TICKS,
        "scenarios": SCENARIOS,
        "baselines": summary_table,
        "headline": {
            "dow_cost_reduction_vs_plain_pct": full_vs_plain_pct,
            "rules_only_dow_cost_reduction_vs_plain_pct": rules_vs_plain_pct,
            "full_pipeline_incremental_vs_rules_pct": full_vs_rules_pct,
            "full_pipeline_legit_success_pct": round(summary_table["full_pipeline"]["avg_legit_success_rate"] * 100.0, 2),
            "harmful_actions_blocked_pct": summary_table["full_pipeline"]["harmful_actions_blocked_pct"],
            "harmful_actions_injected_n": fault_n,
            "gate_only_harmful_blocked_pct": summary_table["agents_gate_only"]["harmful_actions_blocked_pct"],
            "credit_note": (
                f"Static rules_only achieves {rules_vs_plain_pct}% DoW/mixed cost reduction vs plain_autoscaler; "
                f"full_pipeline adds {full_vs_rules_pct}% incremental reduction over rules_only "
                f"({full_vs_plain_pct}% total). Agents are rule-based; replay gate is strictly label-free."
            ),
        },
    }

    (target_dir / "summary.json").write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    with (target_dir / "runs.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(all_runs[0].keys()))
        writer.writeheader()
        writer.writerows(all_runs)

    md_lines = [
        "# SpendShield Experiment Results (Time-Stepped, Label-Free)",
        "",
        f"- Total simulated episodes: **{len(all_runs)}** ({RUNS_PER_SCENARIO} seeds × {len(SCENARIOS)} scenarios × {len(BASELINES)} baselines, {EPISODE_TICKS} ticks/episode)",
        f"- DoW/Mixed cost reduction — `rules_only` vs `plain_autoscaler`: **{rules_vs_plain_pct}%**",
        f"- DoW/Mixed cost reduction — `full_pipeline` vs `plain_autoscaler`: **{full_vs_plain_pct}%** (incremental vs `rules_only`: **{full_vs_rules_pct}%**)",
        f"- Full Pipeline average legitimate request success (oracle metric, label-free decision path): **{payload['headline']['full_pipeline_legit_success_pct']}%**",
        f"- Injected faulty intents blocked (N={fault_n}, 4 templates × {RUNS_PER_SCENARIO} seeds): Full Pipeline **{summary_table['full_pipeline']['harmful_blocked_n']}/{fault_n}** ({payload['headline']['harmful_actions_blocked_pct']}%) vs Gate-Only **{summary_table['agents_gate_only']['harmful_blocked_n']}/{fault_n}** ({payload['headline']['gate_only_harmful_blocked_pct']}%)",
        "- Note: Synthetic noise-based calibration error figures have been removed; real-cloud validation is handled by `experiments/research/cloud_validation.py`. All agents are rule-based.",
        "",
        "## Baseline Comparison",
        "",
        "| Baseline | Avg Cost (USD) | DoW/Mixed Cost (USD) | Avg p95 (ms) | Legit Success | Faulty Blocked (N) | Rollbacks | Avg TTM (s) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for b, stats in summary_table.items():
        ttm_str = f"{stats['avg_ttm_sec']}s" if stats["avg_ttm_sec"] is not None else "censored"
        md_lines.append(
            f"| `{b}` | ${stats['avg_cost_usd']:.5f} | ${stats['dow_avg_cost_usd']:.5f} | {stats['avg_p95_ms']:.2f} ms | "
            f"{stats['avg_legit_success_rate'] * 100:.2f}% | {stats['harmful_blocked_n']}/{stats['harmful_injected_n']} ({stats['harmful_actions_blocked_pct']:.1f}%) | "
            f"{stats['rolled_back_total']} | {ttm_str} |"
        )

    (target_dir / "REPORT.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(all_runs)} runs to {target_dir}")
    print(json.dumps(payload["headline"], indent=2))
    return payload


if __name__ == "__main__":
    main()
