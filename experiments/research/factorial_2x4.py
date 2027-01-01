"""2x4 factorial experiment isolating gate effect, post-promotion re-check effect, and interaction.

Factors:
  - gate    in {replay_gate, ccv_conformal, oracle_label_gate (replay-only labels), parr}
  - recheck in {False, True} (shared full-window total-harm trusted-cohort re-check & TTL expiry)

Note on oracle_label_gate: renamed in reports to ``oracle_replay_gate`` because it receives ground-truth
labels only inside the replay gate; it is NOT an omniscient controller upper bound.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]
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
    "experiments/research",
):
    _p = str(_ROOT / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from adversaries import AdversaryConfig, Knowledge, make_adversary
from baselines import GATE_BASELINES, run_baseline_episode
from stats import bootstrap_ci, holm_bonferroni, paired_wilcoxon
from workloads import load_workload_arrival

DISPLAY_NAME = {
    "replay_gate": "replay_gate",
    "ccv_conformal": "ccv_conformal",
    "oracle_label_gate": "oracle_replay_gate",
    "parr": "parr",
}

RQ2_CELLS: list[tuple[str, str]] = [
    (sc, adv)
    for sc in ("flash_crowd_newcomers", "flash_crowd", "normal_load")
    for adv in ("A2", "A3", "A4", "A5", "A6")
]
RQ3_CELLS: list[tuple[str, str]] = [
    ("flash_crowd_newcomers", "none"),
    ("flash_plus_stealth", "none"),
]


def _worker(args: tuple[str, str, str, str, bool, int, int, list[int] | None]) -> dict[str, Any]:
    suite_tag, scenario, adv_kind, gate, recheck, seed, ticks, arrival = args
    adv = None
    if adv_kind != "none":
        adv = make_adversary(
            AdversaryConfig(
                kind=adv_kind,  # type: ignore[arg-type]
                attack_fraction=0.45,
                knowledge=Knowledge.FEATURES,
                seed=seed,
                aging_days=1.1 if adv_kind == "A5" else 0.0,
                aging_req_per_day=20 if adv_kind == "A5" else 0,
            )
        )
    ep = run_baseline_episode(
        gate,
        scenario,
        seed,
        ticks=ticks,
        adversary=adv,
        arrival=arrival,
        enable_recheck=recheck,
    )
    return {
        "suite": suite_tag,
        "scenario": scenario,
        "adversary": adv_kind,
        "gate": gate,
        "gate_display": DISPLAY_NAME.get(gate, gate),
        "recheck": int(recheck),
        "seed": seed,
        "trusted_legit_success": ep.trusted_legit_success_rate,
        "aged_trusted_legit_success": (
            ep.aged_trusted_legit_success_rate
            if ep.aged_trusted_legit_success_rate is not None
            else ep.trusted_legit_success_rate
        ),
        "newcomer_legit_success": (
            ep.newcomer_legit_success_rate if ep.newcomer_legit_success_rate is not None else 1.0
        ),
        "attack_cost_usd": ep.attack_cost_usd,
        "reverted": sum(1 for d in ep.decision_trace if d.get("stage") == "reverted"),
        "expired": sum(1 for d in ep.decision_trace if d.get("stage") == "expired"),
    }


def compute_decomposition(rows: list[dict[str, Any]], metric: str) -> dict[str, Any]:
    """Compute exact cell means, gate effects, re-check effects, and (parr vs base) x recheck interaction."""
    by_cell: dict[tuple[str, bool], dict[int, float]] = {}
    for r in rows:
        key = (str(r["gate"]), bool(int(r["recheck"])))
        by_cell.setdefault(key, {})[int(r["seed"])] = float(r[metric])

    cells: dict[str, Any] = {}
    for g in GATE_BASELINES:
        for rc in (False, True):
            vals = [by_cell[(g, rc)][s] for s in sorted(by_cell.get((g, rc), {}))]
            cells[f"{g}|recheck={int(rc)}"] = bootstrap_ci(vals)

    recheck_effect: dict[str, Any] = {}
    for g in GATE_BASELINES:
        common = sorted(set(by_cell.get((g, False), {})) & set(by_cell.get((g, True), {})))
        diffs = [by_cell[(g, True)][s] - by_cell[(g, False)][s] for s in common]
        w = paired_wilcoxon(
            [by_cell[(g, True)][s] for s in common],
            [by_cell[(g, False)][s] for s in common],
        )
        recheck_effect[g] = {"diff_ci95": bootstrap_ci(diffs), "wilcoxon": w}

    gate_effect: dict[str, dict[str, Any]] = {"recheck=0": {}, "recheck=1": {}}
    interaction: dict[str, Any] = {}
    others = [g for g in GATE_BASELINES if g != "parr"]
    for rc_flag, rc_label in ((False, "recheck=0"), (True, "recheck=1")):
        raw_p: list[float] = []
        for b in others:
            common = sorted(set(by_cell.get(("parr", rc_flag), {})) & set(by_cell.get((b, rc_flag), {})))
            diffs = [by_cell[("parr", rc_flag)][s] - by_cell[(b, rc_flag)][s] for s in common]
            w = paired_wilcoxon(
                [by_cell[("parr", rc_flag)][s] for s in common],
                [by_cell[(b, rc_flag)][s] for s in common],
            )
            gate_effect[rc_label][b] = {"diff_ci95": bootstrap_ci(diffs), "wilcoxon": w}
            raw_p.append(w["p_value"])
        for b, pa in zip(others, holm_bonferroni(raw_p)):
            gate_effect[rc_label][b]["wilcoxon"]["p_holm"] = pa

    for b in others:
        common = sorted(
            set(by_cell.get(("parr", False), {}))
            & set(by_cell.get(("parr", True), {}))
            & set(by_cell.get((b, False), {}))
            & set(by_cell.get((b, True), {}))
        )
        inter_vals = [
            (by_cell[("parr", True)][s] - by_cell[("parr", False)][s])
            - (by_cell[(b, True)][s] - by_cell[(b, False)][s])
            for s in common
        ]
        interaction[b] = bootstrap_ci(inter_vals)

    return {
        "cells": cells,
        "recheck_effect": recheck_effect,
        "gate_effect_parr_minus_base": gate_effect,
        "interaction_parr_vs_base_x_recheck": interaction,
    }


def _fmt(c: dict[str, Any], pct: bool = False, usd: bool = False) -> str:
    m = c["mean"]
    if pct:
        return f"{m*100:.2f}%"
    if usd:
        return f"${m:.5f}"
    return f"{m:+.5f}"


def _fmt_diff(c: dict[str, Any], pct: bool = False, usd: bool = False) -> str:
    m = c["mean"]
    if pct:
        return f"{m*100:+.2f} pp"
    if usd:
        return f"${m:+.5f}"
    return f"{m:+.5f}"


def run_factorial(
    *,
    seeds: int = 30,
    ticks: int = 24,
    workers: int | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    target_dir = out_dir or (_ROOT / "experiments" / "results" / "research")
    target_dir.mkdir(parents=True, exist_ok=True)
    n_workers = workers if workers is not None else max(1, os.cpu_count() or 2)
    seed_list = [3000 + i * 19 for i in range(seeds)]
    arrival, trace_meta = load_workload_arrival(None, seed=42, ticks=ticks)

    tasks: list[tuple[str, str, str, str, bool, int, int, list[int] | None]] = []
    for sc, adv in RQ2_CELLS:
        for s in seed_list:
            tasks.append(("RQ2", sc, adv, "plain_autoscaler", False, s, ticks, arrival))
        for g in GATE_BASELINES:
            for rc in (False, True):
                for s in seed_list:
                    tasks.append(("RQ2", sc, adv, g, rc, s, ticks, arrival))
    for sc, adv in RQ3_CELLS:
        for s in seed_list:
            tasks.append(("RQ3", sc, adv, "plain_autoscaler", False, s, ticks, arrival))
        for g in GATE_BASELINES:
            for rc in (False, True):
                for s in seed_list:
                    tasks.append(("RQ3", sc, adv, g, rc, s, ticks, arrival))

    if n_workers > 1 and len(tasks) > 2:
        with ProcessPoolExecutor(max_workers=n_workers) as ex:
            rows = list(ex.map(_worker, tasks))
    else:
        rows = [_worker(t) for t in tasks]

    csv_path = target_dir / "factorial_2x4.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    metrics = ("trusted_legit_success", "aged_trusted_legit_success", "newcomer_legit_success", "attack_cost_usd")
    summary: dict[str, Any] = {
        "design": "2x4 factorial (recheck in {0, 1} x gate in {replay_gate, ccv_conformal, oracle_replay_gate, parr})",
        "seeds": seeds,
        "ticks": ticks,
        "workload_trace": trace_meta,
        "oracle_note": (
            "oracle_label_gate is displayed as oracle_replay_gate: ground-truth labels are supplied ONLY "
            "to the replay gate, not to the agent proposer, canary, or post-promotion re-check."
        ),
        "scenarios": {},
    }

    all_cells = [("RQ2", sc, adv) for sc, adv in RQ2_CELLS] + [("RQ3", sc, adv) for sc, adv in RQ3_CELLS]
    losses: list[dict[str, Any]] = []
    ccv_diff_cells = 0
    ccv_total_cells = 0
    for tag, sc, adv in all_cells:
        sub = [r for r in rows if r["suite"] == tag and r["scenario"] == sc and r["adversary"] == adv]
        key = f"{tag}:{sc}:{adv}"
        dec_map = {m: compute_decomposition(sub, m) for m in metrics}
        # Add plain_autoscaler reference mean & CI per metric
        plain_vals = {
            m: bootstrap_ci([float(r[m]) for r in sub if r["gate"] == "plain_autoscaler"])
            for m in metrics
        }
        dec_map["plain_autoscaler"] = plain_vals
        summary["scenarios"][key] = dec_map

        # Audit every cell where PARR (recheck=1) strictly loses to any baseline (higher cost or lower avail by > 1e-4)
        for m in metrics:
            parr_mean = dec_map[m]["cells"]["parr|recheck=1"]["mean"]
            higher_is_better = (m != "attack_cost_usd")
            # Compare vs plain_autoscaler
            pl_mean = plain_vals[m]["mean"]
            if (higher_is_better and parr_mean < pl_mean - 1e-4) or (not higher_is_better and parr_mean > pl_mean + 1e-6):
                losses.append({
                    "scenario": key,
                    "metric": m,
                    "vs": "plain_autoscaler",
                    "parr_on": parr_mean,
                    "other": pl_mean,
                    "diff": round(parr_mean - pl_mean, 6),
                })
            # Compare vs other gate baselines at recheck=1
            for b in ("replay_gate", "ccv_conformal", "oracle_label_gate"):
                b_mean = dec_map[m]["cells"][f"{b}|recheck=1"]["mean"]
                if (higher_is_better and parr_mean < b_mean - 1e-4) or (not higher_is_better and parr_mean > b_mean + 1e-6):
                    losses.append({
                        "scenario": key,
                        "metric": m,
                        "vs": f"{DISPLAY_NAME.get(b, b)}@rc1",
                        "parr_on": parr_mean,
                        "other": b_mean,
                        "diff": round(parr_mean - b_mean, 6),
                    })

        # Count how often ccv_conformal differs from replay_gate
        for rc in (0, 1):
            ccv_total_cells += 1
            c_t = dec_map["trusted_legit_success"]["cells"][f"ccv_conformal|recheck={rc}"]["mean"]
            r_t = dec_map["trusted_legit_success"]["cells"][f"replay_gate|recheck={rc}"]["mean"]
            c_c = dec_map["attack_cost_usd"]["cells"][f"ccv_conformal|recheck={rc}"]["mean"]
            r_c = dec_map["attack_cost_usd"]["cells"][f"replay_gate|recheck={rc}"]["mean"]
            if abs(c_t - r_t) > 1e-6 or abs(c_c - r_c) > 1e-7:
                ccv_diff_cells += 1

    summary["parr_losses_at_recheck1"] = losses
    summary["ccv_vs_replay_diff_scenario_cells"] = {"differing": ccv_diff_cells, "total": ccv_total_cells}

    (target_dir / "factorial_2x4_summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    _write_markdown(summary, target_dir / "REPORT_FACTORIAL_2X4.md")
    print(f"Wrote 2x4 factorial report to {target_dir / 'REPORT_FACTORIAL_2X4.md'} ({len(rows)} rows)")
    return summary


def _write_markdown(summary: dict[str, Any], out_path: Path) -> None:
    lines = [
        "# 2×4 Factorial Decomposition: Gate Effect vs. Post-Promotion Re-Check Effect",
        "",
        f"- Design: `{summary['design']}` | Seeds: **{summary['seeds']}** | Ticks/episode: **{summary['ticks']}**",
        f"- Workload arrival source: `{summary['workload_trace']['source']}` ({summary['workload_trace']['note']})",
        f"- **Oracle baseline note:** {summary['oracle_note']}",
        "- **Label-free re-check limitation:** Extending `recheck_active()` with the `delta_U` bound prevents genuine newcomer overflow harm **without reading labels**, so it cannot distinguish a real newcomer flash crowd from a stealth attacker surge inside `U` (reverting an overflowing quarantine admits stealth traffic up to `m_bar`).",
        f"- **CCV vs. replay_gate:** Online replay-vs-canary residual calibration caused `ccv_conformal` to differ from `replay_gate` in **{summary.get('ccv_vs_replay_diff_scenario_cells', {}).get('differing', 0)}/{summary.get('ccv_vs_replay_diff_scenario_cells', {}).get('total', 0)}** scenario×recheck cells.",
        "- Every gate-based baseline receives the exact same `ProvenanceLedger`, candidate actions, and (when `recheck=1`) the exact same full-window total-harm `recheck_active()` (both `delta_T` and `delta_U`) + TTL expiry.",
        "",
    ]
    if "parr_losses_at_recheck1" in summary:
        lines.extend([
            "## Cells Where PARR (`recheck=1`) Loses",
            "",
            "| Scenario | Metric | Opponent | PARR (rc=1) | Opponent | Diff (PARR − Opp) |",
            "|---|---|---|---:|---:|---:|",
        ])
        for row in summary["parr_losses_at_recheck1"]:
            if row["metric"] == "attack_cost_usd":
                p_s, o_s, d_s = f"${row['parr_on']:.5f}", f"${row['other']:.5f}", f"${row['diff']:+.5f}"
            else:
                p_s, o_s, d_s = f"{row['parr_on']*100:.2f}%", f"{row['other']*100:.2f}%", f"{row['diff']*100:+.2f} pp"
            lines.append(f"| `{row['scenario']}` | `{row['metric']}` | `{row['vs']}` | {p_s} | {o_s} | {d_s} |")
        if not summary["parr_losses_at_recheck1"]:
            lines.append("| (none) | — | — | — | — | — |")
        lines.append("")

    for key, mdict in summary["scenarios"].items():
        tag, sc, adv = key.split(":")
        title = f"{tag} · `{sc}`" + (f" + `{adv}`" if adv != "none" else " (no external adv)")
        lines.extend([f"## {title}", ""])

        # Table 1: plain_autoscaler reference + all 8 factorial cells (recheck 0 and 1)
        lines.append("| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |")
        lines.append("|---|---:|---:|---:|---:|---:|")
        if "plain_autoscaler" in mdict:
            pl = mdict["plain_autoscaler"]
            lines.append(
                f"| `plain_autoscaler` | — | "
                f"{_fmt(pl['trusted_legit_success'], pct=True)} | "
                f"{_fmt(pl['aged_trusted_legit_success'], pct=True)} | "
                f"{_fmt(pl['newcomer_legit_success'], pct=True)} | "
                f"{_fmt(pl['attack_cost_usd'], usd=True)} |"
            )
        for g in GATE_BASELINES:
            disp = DISPLAY_NAME.get(g, g)
            for rc in (0, 1):
                ck = f"{g}|recheck={rc}"
                lines.append(
                    f"| `{disp}` | {rc} | "
                    f"{_fmt(mdict['trusted_legit_success']['cells'][ck], pct=True)} | "
                    f"{_fmt(mdict['aged_trusted_legit_success']['cells'][ck], pct=True)} | "
                    f"{_fmt(mdict['newcomer_legit_success']['cells'][ck], pct=True)} | "
                    f"{_fmt(mdict['attack_cost_usd']['cells'][ck], usd=True)} |"
                )
        lines.append("")

        # Table 2: Decomposed effects (re-check effect per gate, gate effect at rc=0 and rc=1, interaction)
        lines.append("**Decomposition (mean paired differences, 30 seeds):**")
        lines.append("")
        lines.append("| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |")
        lines.append("|---|---:|---:|---:|---:|")
        for g in GATE_BASELINES:
            disp = DISPLAY_NAME.get(g, g)
            lines.append(
                f"| Re-check (`{disp}`: on − off) | "
                f"{_fmt_diff(mdict['trusted_legit_success']['recheck_effect'][g]['diff_ci95'], pct=True)} | "
                f"{_fmt_diff(mdict['aged_trusted_legit_success']['recheck_effect'][g]['diff_ci95'], pct=True)} | "
                f"{_fmt_diff(mdict['newcomer_legit_success']['recheck_effect'][g]['diff_ci95'], pct=True)} | "
                f"{_fmt_diff(mdict['attack_cost_usd']['recheck_effect'][g]['diff_ci95'], usd=True)} |"
            )
        for b in ("replay_gate", "ccv_conformal", "oracle_label_gate"):
            disp = DISPLAY_NAME.get(b, b)
            for rc_lbl in ("recheck=0", "recheck=1"):
                lines.append(
                    f"| Gate (`parr` − `{disp}` @ {rc_lbl}) | "
                    f"{_fmt_diff(mdict['trusted_legit_success']['gate_effect_parr_minus_base'][rc_lbl][b]['diff_ci95'], pct=True)} | "
                    f"{_fmt_diff(mdict['aged_trusted_legit_success']['gate_effect_parr_minus_base'][rc_lbl][b]['diff_ci95'], pct=True)} | "
                    f"{_fmt_diff(mdict['newcomer_legit_success']['gate_effect_parr_minus_base'][rc_lbl][b]['diff_ci95'], pct=True)} | "
                    f"{_fmt_diff(mdict['attack_cost_usd']['gate_effect_parr_minus_base'][rc_lbl][b]['diff_ci95'], usd=True)} |"
                )
            lines.append(
                f"| Interaction (`parr` vs `{disp}` × recheck) | "
                f"{_fmt_diff(mdict['trusted_legit_success']['interaction_parr_vs_base_x_recheck'][b], pct=True)} | "
                f"{_fmt_diff(mdict['aged_trusted_legit_success']['interaction_parr_vs_base_x_recheck'][b], pct=True)} | "
                f"{_fmt_diff(mdict['newcomer_legit_success']['interaction_parr_vs_base_x_recheck'][b], pct=True)} | "
                f"{_fmt_diff(mdict['attack_cost_usd']['interaction_parr_vs_base_x_recheck'][b], usd=True)} |"
            )
        lines.append("")

    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=30)
    parser.add_argument("--ticks", type=int, default=24)
    parser.add_argument("--workers", type=int, default=max(1, os.cpu_count() or 2))
    args = parser.parse_args()
    run_factorial(seeds=args.seeds, ticks=args.ticks, workers=args.workers)


if __name__ == "__main__":
    main()
