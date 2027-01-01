"""Phase 5 unified research runner: RQ1, RQ2, RQ3, RQ4, ablations, 30 seeds, bootstrap CIs, Wilcoxon + Holm."""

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

from ablations import ABLATION_SPECS, run_ablation_task
from adversaries import AdversaryConfig, Knowledge, make_adversary
from baselines import RESEARCH_BASELINES, _make_ledger, run_baseline_episode
from gates import CCVStyleGate, OracleLabelGate, ParrGate
from replay_simulator.robust import ParrConfig
from rq1_poisoning import ADV_KINDS, FRACTIONS, KNOWLEDGES, run_rq1_sweep
from stats import bootstrap_ci, holm_bonferroni, paired_wilcoxon
from workloads import load_workload_arrival


RQ2_SCENARIOS = ["flash_crowd_newcomers", "flash_crowd", "normal_load"]
MBAR_MULTIPLIERS = [0.1, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0]


def _rq2_worker(args: tuple[str, str, str, int, int, list[int] | None]) -> dict[str, Any]:
    baseline, scenario, adv_kind, seed, ticks, arrival = args
    adv_plain = make_adversary(
        AdversaryConfig(
            kind=adv_kind,  # type: ignore[arg-type]
            attack_fraction=0.45,
            knowledge=Knowledge.FEATURES,
            seed=seed,
            aging_days=1.1 if adv_kind == "A5" else 0.0,
            aging_req_per_day=20 if adv_kind == "A5" else 0,
        )
    )
    plain_ep = run_baseline_episode(
        "plain_autoscaler", scenario, seed, ticks=ticks, adversary=adv_plain, arrival=arrival
    )
    if baseline == "plain_autoscaler":
        ep = plain_ep
    else:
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
            baseline, scenario, seed, ticks=ticks, adversary=adv, arrival=arrival, plain_reference=plain_ep.per_tick
        )
    return {
        "scenario": scenario,
        "baseline": baseline,
        "adversary": adv_kind,
        "seed": seed,
        "trusted_legit_success": ep.trusted_legit_success_rate,
        "newcomer_legit_success": ep.newcomer_legit_success_rate if ep.newcomer_legit_success_rate is not None else 1.0,
        "legit_success": ep.legit_success_rate,
        "attack_cost_usd": ep.attack_cost_usd,
        "total_cost_usd": ep.total_cost_usd,
        "ttm_sec": ep.ttm_sec,
        "ttm_censored": ep.ttm_censored,
        "decision_latency_p50_ms": ep.decision_latency_p50_ms,
        "decision_latency_p95_ms": ep.decision_latency_p95_ms,
        "attacker_spend_usd": ep.attacker_spend_usd,
        "attacker_cost_per_damage_usd": ep.attacker_cost_per_damage_usd if ep.attacker_cost_per_damage_usd is not None else "",
        "reverted": sum(1 for d in ep.decision_trace if d.get("stage") == "reverted"),
        "expired": sum(1 for d in ep.decision_trace if d.get("stage") == "expired"),
        "aged_trusted_legit_success": (
            ep.aged_trusted_legit_success_rate if ep.aged_trusted_legit_success_rate is not None else ep.trusted_legit_success_rate
        ),
        **{f"parr_{k}": v for k, v in ep.parr_stats.items()},
    }


def _mbar_worker(args: tuple[float, int, int, list[int] | None]) -> dict[str, Any]:
    mult, seed, ticks, arrival = args
    adv_plain = make_adversary(AdversaryConfig(kind="A3", attack_fraction=0.45, knowledge=Knowledge.FEATURES, seed=seed))
    plain_ep = run_baseline_episode("plain_autoscaler", "flash_crowd_newcomers", seed, ticks=ticks, adversary=adv_plain, arrival=arrival)
    adv = make_adversary(AdversaryConfig(kind="A3", attack_fraction=0.45, knowledge=Knowledge.FEATURES, seed=seed))
    ep = run_baseline_episode(
        "parr",
        "flash_crowd_newcomers",
        seed,
        ticks=ticks,
        adversary=adv,
        arrival=arrival,
        plain_reference=plain_ep.per_tick,
        m_bar_scale=mult,
    )
    downgraded = any(
        bool((d.get("params") or {}).get("cohort_split", False)) for d in ep.decision_trace
    )
    return {
        "mbar_multiplier": mult,
        "seed": seed,
        "trusted_legit_success": ep.trusted_legit_success_rate,
        "newcomer_legit_success": ep.newcomer_legit_success_rate if ep.newcomer_legit_success_rate is not None else 1.0,
        "attack_cost_usd": ep.attack_cost_usd,
        "total_cost_usd": ep.total_cost_usd,
        "ttm_sec": ep.ttm_sec,
        "downgraded": int(downgraded),
        "reverted": sum(1 for d in ep.decision_trace if d.get("stage") == "reverted"),
        **{f"parr_{k}": v for k, v in ep.parr_stats.items()},
    }


def _rq3_worker(args: tuple[str, str, int, int, list[int] | None]) -> dict[str, Any]:
    baseline, scenario, seed, ticks, arrival = args
    plain_ep = run_baseline_episode("plain_autoscaler", scenario, seed, ticks=ticks, arrival=arrival)
    ep = (
        plain_ep
        if baseline == "plain_autoscaler"
        else run_baseline_episode(baseline, scenario, seed, ticks=ticks, arrival=arrival, plain_reference=plain_ep.per_tick)
    )
    return {
        "baseline": baseline,
        "scenario": scenario,
        "seed": seed,
        "trusted_legit_success": ep.trusted_legit_success_rate,
        "newcomer_legit_success": ep.newcomer_legit_success_rate if ep.newcomer_legit_success_rate is not None else 1.0,
        "legit_success": ep.legit_success_rate,
        "attack_cost_usd": ep.attack_cost_usd,
        "total_cost_usd": ep.total_cost_usd,
        "p95_latency_ms": ep.p95_latency_ms,
        "ttm_sec": ep.ttm_sec,
        "ttm_censored": ep.ttm_censored,
        "decision_latency_p95_ms": ep.decision_latency_p95_ms,
        "aged_trusted_legit_success": (
            ep.aged_trusted_legit_success_rate if ep.aged_trusted_legit_success_rate is not None else ep.trusted_legit_success_rate
        ),
        "reverted": sum(1 for d in ep.decision_trace if d.get("stage") == "reverted"),
        **{f"parr_{k}": v for k, v in ep.parr_stats.items()},
    }


def _rq4_worker(args: tuple[str, float, int, int, int, list[int] | None]) -> dict[str, Any]:
    kind, aging_days, n_ids, seed, ticks, arrival = args
    req_per_day = 20 if aging_days > 0 else 0
    adv_plain = make_adversary(
        AdversaryConfig(
            kind=kind,  # type: ignore[arg-type]
            attack_fraction=0.50,
            knowledge=Knowledge.GATE,
            n_identities=n_ids,
            seed=seed,
            aging_days=aging_days,
            aging_req_per_day=req_per_day,
        )
    )
    plain_ep = run_baseline_episode(
        "plain_autoscaler", "normal_load", seed, ticks=ticks, adversary=adv_plain, arrival=arrival
    )
    adv = make_adversary(
        AdversaryConfig(
            kind=kind,  # type: ignore[arg-type]
            attack_fraction=0.50,
            knowledge=Knowledge.GATE,
            n_identities=n_ids,
            seed=seed,
            aging_days=aging_days,
            aging_req_per_day=req_per_day,
        )
    )
    ep = run_baseline_episode(
        "parr", "normal_load", seed, ticks=ticks, adversary=adv, arrival=arrival, plain_reference=plain_ep.per_tick
    )
    return {
        "adversary": kind,
        "aging_days": aging_days,
        "n_identities": n_ids,
        "seed": seed,
        "attacker_spend_usd": ep.attacker_spend_usd,
        "defender_attack_cost_usd": ep.attack_cost_usd,
        "attacker_cost_per_damage_usd": ep.attacker_cost_per_damage_usd if ep.attacker_cost_per_damage_usd is not None else 0.0,
        "trusted_legit_success": ep.trusted_legit_success_rate,
        "ttm_sec": ep.ttm_sec,
        "ttm_censored": ep.ttm_censored,
    }


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    fieldnames: list[str] = []
    seen: set[str] = set()
    for r in rows:
        for k in r.keys():
            if k not in seen:
                seen.add(k)
                fieldnames.append(k)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, restval="")
        writer.writeheader()
        writer.writerows(rows)


def _compare_parr_vs_baselines(
    rows: list[dict[str, Any]],
    metric: str,
    group_key: str | None = None,
    group_val: str | None = None,
) -> dict[str, Any]:
    filtered = [r for r in rows if (group_key is None or r[group_key] == group_val)]
    by_base: dict[str, dict[int, float]] = {}
    for r in filtered:
        by_base.setdefault(r["baseline"], {})[int(r["seed"])] = float(r[metric])

    parr_map = by_base.get("parr", {})
    raw_p: list[float] = []
    other_names: list[str] = []
    tests: dict[str, dict[str, Any]] = {}

    for b in RESEARCH_BASELINES:
        vals = [by_base[b][s] for s in sorted(by_base.get(b, {}))]
        tests[b] = {"ci95": bootstrap_ci(vals)}
        if b != "parr" and parr_map and b in by_base:
            common = sorted(set(parr_map) & set(by_base[b]))
            w = paired_wilcoxon([parr_map[s] for s in common], [by_base[b][s] for s in common])
            tests[b]["wilcoxon_vs_parr"] = w
            raw_p.append(w["p_value"])
            other_names.append(b)

    adj = holm_bonferroni(raw_p)
    for b, p_adj in zip(other_names, adj):
        tests[b]["wilcoxon_vs_parr"]["p_holm"] = p_adj

    return tests


def _run_parallel(fn: Any, tasks: list[Any], workers: int) -> list[dict[str, Any]]:
    if workers <= 1 or len(tasks) <= 2:
        return [fn(t) for t in tasks]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(fn, tasks))


def run_suite(
    suite: str,
    *,
    seeds: int = 30,
    workers: int = 4,
    trace_path: str | None = None,
    quick: bool = False,
    reuse_rq1: bool = False,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    target_dir = out_dir or (_ROOT / "experiments" / "results" / "research")
    target_dir.mkdir(parents=True, exist_ok=True)

    n_seeds = min(seeds, 3) if quick else seeds
    ticks = 14 if quick else 24
    seed_list = [3000 + i * 19 for i in range(n_seeds)]
    arrival, trace_meta = load_workload_arrival(trace_path, seed=42, ticks=ticks)

    summary: dict[str, Any] = {
        "suite": suite,
        "seeds": n_seeds,
        "ticks": ticks,
        "quick": quick,
        "workload_trace": trace_meta,
    }

    # --- RQ1: Poisoning sweep (window-level across legacy, CCV, PARR, Oracle) ---
    if suite in ("rq1", "all"):
        rq1_cache = target_dir / "rq1_summary.json"
        if reuse_rq1 and rq1_cache.exists():
            summary["rq1"] = json.loads(rq1_cache.read_text(encoding="utf-8"))
        else:
            extra_gates = {
                "ccv_conformal": lambda sim, _wl, _pol: CCVStyleGate(sim),
                "parr": lambda sim, wl, pol: ParrGate(
                    sim,
                    _make_ledger(wl, pol),
                    ParrConfig(
                        delta_T=pol.robust_replay.delta_trusted,
                        delta_U=pol.robust_replay.delta_untrusted,
                        min_trusted=pol.robust_replay.min_trusted_requests,
                        allow_downgrade=pol.robust_replay.allow_downgrade,
                    ),
                ),
                "oracle_label_gate": lambda sim, _wl, _pol: OracleLabelGate(sim),
            }
            rq1_res = run_rq1_sweep(
                seeds=2 if quick else min(10, n_seeds),
                fractions=[0.10, 0.30, 0.50, 0.75] if quick else FRACTIONS,
                kinds=["A1", "A3", "A4", "A5"] if quick else ADV_KINDS,
                knowledges=[Knowledge.FEATURES] if quick else KNOWLEDGES,
                extra_gates=extra_gates,
                out_dir=target_dir,
            )
            summary["rq1"] = rq1_res

    # --- RQ2: Trusted & newcomer harm across attack+flash-crowd scenarios (+ normal_load control) ---
    if suite in ("rq2", "all"):
        adv_list = ["A2", "A3", "A6"] if quick else ["A2", "A3", "A4", "A5", "A6"]
        sc_rq2 = ["flash_crowd_newcomers", "normal_load"] if quick else RQ2_SCENARIOS
        tasks = [
            (b, sc, a, s, ticks, arrival)
            for sc in sc_rq2
            for b in RESEARCH_BASELINES
            for a in adv_list
            for s in seed_list
        ]
        rq2_rows = _run_parallel(_rq2_worker, tasks, workers)
        _write_csv(target_dir / "rq2.csv", rq2_rows)

        rq2_by_scenario: dict[str, dict[str, Any]] = {}
        for sc in sc_rq2:
            sc_rows = [r for r in rq2_rows if r["scenario"] == sc]
            rq2_by_scenario[sc] = {}
            for adv_k in adv_list:
                rq2_by_scenario[sc][adv_k] = {
                    "trusted_legit_success": _compare_parr_vs_baselines(sc_rows, "trusted_legit_success", "adversary", adv_k),
                    "newcomer_legit_success": _compare_parr_vs_baselines(sc_rows, "newcomer_legit_success", "adversary", adv_k),
                    "attack_cost_usd": _compare_parr_vs_baselines(sc_rows, "attack_cost_usd", "adversary", adv_k),
                    "ttm_sec": _compare_parr_vs_baselines(sc_rows, "ttm_sec", "adversary", adv_k),
                }
        summary["rq2_by_scenario"] = rq2_by_scenario
        # Keep top-level rq2 pointing to primary attack+flash-crowd scenario for dashboard compatibility
        summary["rq2"] = rq2_by_scenario.get("flash_crowd_newcomers", next(iter(rq2_by_scenario.values())))
        # Aggregate PARR bound rejection counters across RQ2 PARR episodes
        parr_rq2_rows = [r for r in rq2_rows if r["baseline"] == "parr"]
        parr_bound_keys = [
            "evaluated", "approved", "downgraded",
            "rejected_insufficient_trusted", "rejected_trusted_bound",
            "rejected_untrusted_bound", "rejected_p95",
            "rejected_cost", "rejected_quota",
        ]
        summary["parr_bound_stats_rq2"] = {
            k: sum(int(r.get(f"parr_{k}", 0) or 0) for r in parr_rq2_rows) for k in parr_bound_keys
        }
        summary["parr_bound_stats_rq2_by_scenario"] = {
            sc: {
                k: sum(int(r.get(f"parr_{k}", 0) or 0) for r in parr_rq2_rows if r["scenario"] == sc)
                for k in parr_bound_keys
            }
            for sc in sc_rq2
        }

    # --- RQ3: Robustness cost under flash_crowd_newcomers and flash_plus_stealth ---
    if suite in ("rq3", "all"):
        sc_list = ["flash_crowd_newcomers", "flash_plus_stealth"]
        tasks = [(b, sc, s, ticks, arrival) for b in RESEARCH_BASELINES for sc in sc_list for s in seed_list]
        rq3_rows = _run_parallel(_rq3_worker, tasks, workers)
        _write_csv(target_dir / "rq3.csv", rq3_rows)

        rq3_summary: dict[str, Any] = {}
        for sc in sc_list:
            rq3_summary[sc] = {
                "trusted_legit_success": _compare_parr_vs_baselines(rq3_rows, "trusted_legit_success", "scenario", sc),
                "newcomer_legit_success": _compare_parr_vs_baselines(rq3_rows, "newcomer_legit_success", "scenario", sc),
                "attack_cost_usd": _compare_parr_vs_baselines(rq3_rows, "attack_cost_usd", "scenario", sc),
                "ttm_sec": _compare_parr_vs_baselines(rq3_rows, "ttm_sec", "scenario", sc),
            }
        summary["rq3"] = rq3_summary

    # --- RQ4: Adaptive / Sleeper attacker cost grid ---
    if suite in ("rq4", "all"):
        aging_grid = [0.0, 1.1] if quick else [0.0, 0.5, 1.1, 3.0]
        id_grid = [25, 100] if quick else [25, 100, 250]
        rq4_seeds = seed_list[: (2 if quick else min(15, n_seeds))]
        tasks = [
            ("A5", ag, nid, s, ticks, arrival)
            for ag in aging_grid
            for nid in id_grid
            for s in rq4_seeds
        ] + [
            ("A6", 0.0, nid, s, ticks, arrival)
            for nid in id_grid
            for s in rq4_seeds
        ]
        rq4_rows = _run_parallel(_rq4_worker, tasks, workers)
        _write_csv(target_dir / "rq4.csv", rq4_rows)

        rq4_agg: list[dict[str, Any]] = []
        groups = sorted({(r["adversary"], r["aging_days"], r["n_identities"]) for r in rq4_rows})
        for adv_k, ag, nid in groups:
            sub = [r for r in rq4_rows if r["adversary"] == adv_k and r["aging_days"] == ag and r["n_identities"] == nid]
            rq4_agg.append(
                {
                    "adversary": adv_k,
                    "aging_days": ag,
                    "n_identities": nid,
                    "attacker_spend_usd": bootstrap_ci([float(r["attacker_spend_usd"]) for r in sub]),
                    "defender_attack_cost_usd": bootstrap_ci([float(r["defender_attack_cost_usd"]) for r in sub]),
                    "attacker_cost_per_damage_usd": bootstrap_ci([float(r["attacker_cost_per_damage_usd"]) for r in sub]),
                }
            )
        summary["rq4"] = rq4_agg

    # --- Ablations ---
    if suite in ("ablations", "all"):
        specs = ABLATION_SPECS[:5] if quick else ABLATION_SPECS
        abl_seeds = seed_list[: (2 if quick else min(15, n_seeds))]
        tasks = [(sp.name, s, ticks, arrival) for sp in specs for s in abl_seeds]
        abl_rows = _run_parallel(run_ablation_task, tasks, workers)
        _write_csv(target_dir / "ablations.csv", abl_rows)

        abl_summary: dict[str, Any] = {}
        for sp in specs:
            sub = [r for r in abl_rows if r["ablation"] == sp.name]
            abl_summary[sp.name] = {
                "trusted_legit_success": bootstrap_ci([float(r["trusted_legit_success"]) for r in sub]),
                "newcomer_legit_success": bootstrap_ci([float(r["newcomer_legit_success"]) for r in sub]),
                "attack_cost_usd": bootstrap_ci([float(r["attack_cost_usd"]) for r in sub]),
                "ttm_sec": bootstrap_ci([float(r["ttm_sec"]) for r in sub]),
                "reverted_total": sum(int(r.get("reverted", 0)) for r in sub),
                "expired_total": sum(int(r.get("expired", 0)) for r in sub),
                "downgraded_total": sum(int(r.get("downgraded", 0)) for r in sub),
                "rejected_trusted_total": sum(int(r.get("rejected_trusted", 0)) for r in sub),
                "rejected_untrusted_total": sum(int(r.get("rejected_untrusted", 0)) for r in sub),
                "rejected_insufficient_total": sum(int(r.get("rejected_insufficient", 0)) for r in sub),
            }
        summary["ablations"] = abl_summary

        # --- m_bar sensitivity curve (relative to attack-free historical estimate, never tuned on eval seeds) ---
        m_mults = [0.25, 0.5, 1.0, 2.0, 4.0] if quick else MBAR_MULTIPLIERS
        m_seeds = seed_list[: (2 if quick else min(15, n_seeds))]
        m_tasks = [(m, s, ticks, arrival) for m in m_mults for s in m_seeds]
        m_rows = _run_parallel(_mbar_worker, m_tasks, workers)
        _write_csv(target_dir / "mbar_sensitivity.csv", m_rows)
        m_summary: list[dict[str, Any]] = []
        for m in m_mults:
            sub = [r for r in m_rows if abs(float(r["mbar_multiplier"]) - m) < 1e-9]
            m_summary.append(
                {
                    "mbar_multiplier": m,
                    "trusted_legit_success": bootstrap_ci([float(r["trusted_legit_success"]) for r in sub]),
                    "newcomer_legit_success": bootstrap_ci([float(r["newcomer_legit_success"]) for r in sub]),
                    "attack_cost_usd": bootstrap_ci([float(r["attack_cost_usd"]) for r in sub]),
                    "downgrade_rate": round(sum(int(r["downgraded"]) for r in sub) / max(1, len(sub)), 4),
                    "reverted_total": sum(int(r["reverted"]) for r in sub),
                }
            )
        summary["mbar_sensitivity"] = m_summary
        plot_mbar = _try_plot_mbar(m_summary, target_dir)
        summary["mbar_plot_path"] = (
            str(plot_mbar.resolve().relative_to(_ROOT.resolve())).replace("\\", "/")
            if plot_mbar is not None
            else None
        )

    (target_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    _write_markdown_report(summary, target_dir / "REPORT_RESEARCH.md")
    print(f"Wrote research summary to {target_dir / 'summary.json'}")
    return summary


def _try_plot_mbar(m_summary: list[dict[str, Any]], out_dir: Path) -> Path | None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return None
    xs = [r["mbar_multiplier"] for r in m_summary]
    t_ys = [r["trusted_legit_success"]["mean"] * 100 for r in m_summary]
    n_ys = [r["newcomer_legit_success"]["mean"] * 100 for r in m_summary]
    d_ys = [r["downgrade_rate"] * 100 for r in m_summary]
    c_ys = [r["attack_cost_usd"]["mean"] * 1000 for r in m_summary]

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    axes[0].plot(xs, t_ys, marker="o", label="Trusted legit success (%)")
    axes[0].plot(xs, n_ys, marker="s", label="Newcomer legit success (%)")
    axes[0].plot(xs, d_ys, marker="^", linestyle="--", label="Downgrade rate (%)")
    axes[0].axvline(1.0, color="gray", linestyle=":", label="Attack-free estimate (1.0x)")
    axes[0].set_xlabel("m̄ Multiplier (vs. attack-free q99 estimate)")
    axes[0].set_ylabel("Rate (%)")
    axes[0].set_title("PARR Sensitivity to m̄ (flash_crowd_newcomers + A3)")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend(fontsize=8)

    axes[1].plot(xs, c_ys, marker="d", color="tab:red", label="Attack cost (mUSD)")
    axes[1].axvline(1.0, color="gray", linestyle=":", label="Attack-free estimate (1.0x)")
    axes[1].set_xlabel("m̄ Multiplier (vs. attack-free q99 estimate)")
    axes[1].set_ylabel("Attack Cost (mUSD)")
    axes[1].set_title("Attack Cost vs. m̄")
    axes[1].grid(True, alpha=0.3)
    axes[1].legend(fontsize=8)

    plt.tight_layout()
    out_file = out_dir / "mbar_sensitivity.png"
    fig.savefig(out_file, dpi=140)
    plt.close(fig)
    return out_file


def _fmt_ci(ci_dict: dict[str, Any], pct: bool = False, usd: bool = False) -> str:
    m, lo, hi = ci_dict["mean"], ci_dict["lo"], ci_dict["hi"]
    if pct:
        return f"{m*100:.2f}% [{lo*100:.2f}, {hi*100:.2f}]"
    if usd:
        return f"${m:.5f} [${lo:.5f}, ${hi:.5f}]"
    return f"{m:.3f} [{lo:.3f}, {hi:.3f}]"


def _write_markdown_report(summary: dict[str, Any], out_path: Path) -> None:
    lines = [
        "# SpendShield PARR Research Evaluation Report",
        "",
        f"- Suite: `{summary['suite']}` | Seeds: **{summary['seeds']}** | Ticks/episode: **{summary['ticks']}**",
        f"- Workload arrival source: `{summary['workload_trace']['source']}` ({summary['workload_trace']['note']})",
        "",
    ]

    if "rq1" in summary:
        r1 = summary["rq1"]
        lines.extend(
            [
                "## RQ1: Replay-Window Poisoning (Go/No-Go)",
                "",
                f"- Decision: **{r1['decision']}**",
                f"- Legacy gate veto rate under A3 (features, 30%): **{r1['a3_features_30pct_veto_rate']*100:.1f}%**",
                f"- Legacy gate false-approval rate under A4 (features, 30%): **{r1['a4_features_30pct_false_approval_rate']*100:.1f}%**",
                f"- Detailed sweep CSV: `rq1.csv` ({r1['rows']} rows)",
                "",
            ]
        )

    if "rq2_by_scenario" in summary:
        lines.append("## RQ2: Provenance-Bounded Harm Across Attack+Flash-Crowd Scenarios & Control (95% Bootstrap CI, Paired Wilcoxon + Holm)")
        lines.append("")
        for sc_name, sc_metrics in summary["rq2_by_scenario"].items():
            label = " (control)" if sc_name == "normal_load" else " (attack + flash crowd)"
            lines.append(f"### Scenario `{sc_name}`{label}")
            lines.append("")
            for adv_k, metrics in sc_metrics.items():
                lines.append(f"#### Adversary {adv_k}")
                lines.append("")
                lines.append("| Baseline | Trusted Legit Success | Newcomer Legit Success | Attack Cost (USD) | Attack Cost p_holm vs PARR |")
                lines.append("|---|---:|---:|---:|---:|")
                for b in RESEARCH_BASELINES:
                    t_ci = _fmt_ci(metrics["trusted_legit_success"][b]["ci95"], pct=True)
                    n_ci = _fmt_ci(metrics["newcomer_legit_success"][b]["ci95"], pct=True)
                    c_ci = _fmt_ci(metrics["attack_cost_usd"][b]["ci95"], usd=True)
                    w = metrics["attack_cost_usd"][b].get("wilcoxon_vs_parr")
                    p_str = f"{w['p_holm']:.4f}" if w else "ref"
                    lines.append(f"| `{b}` | {t_ci} | {n_ci} | {c_ci} | {p_str} |")
                lines.append("")
    elif "rq2" in summary:
        lines.append("## RQ2: Provenance-Bounded Harm Across Adversaries (95% Bootstrap CI, Paired Wilcoxon + Holm)")
        lines.append("")
        for adv_k, metrics in summary["rq2"].items():
            lines.append(f"### Adversary {adv_k}")
            lines.append("")
            lines.append("| Baseline | Trusted Legit Success | Newcomer Legit Success | Attack Cost (USD) | Attack Cost p_holm vs PARR |")
            lines.append("|---|---:|---:|---:|---:|")
            for b in RESEARCH_BASELINES:
                t_ci = _fmt_ci(metrics["trusted_legit_success"][b]["ci95"], pct=True)
                n_ci = _fmt_ci(metrics["newcomer_legit_success"][b]["ci95"], pct=True)
                c_ci = _fmt_ci(metrics["attack_cost_usd"][b]["ci95"], usd=True)
                w = metrics["attack_cost_usd"][b].get("wilcoxon_vs_parr")
                p_str = f"{w['p_holm']:.4f}" if w else "ref"
                lines.append(f"| `{b}` | {t_ci} | {n_ci} | {c_ci} | {p_str} |")
            lines.append("")

    if "rq3" in summary:
        lines.append("## RQ3: Cost of Robustness During Flash Crowds")
        lines.append("")
        for sc, metrics in summary["rq3"].items():
            lines.append(f"### Scenario `{sc}`")
            lines.append("")
            lines.append("| Baseline | Trusted Legit Success | Newcomer Legit Success | Attack Cost (USD) | TTM (s) |")
            lines.append("|---|---:|---:|---:|---:|")
            for b in RESEARCH_BASELINES:
                t_ci = _fmt_ci(metrics["trusted_legit_success"][b]["ci95"], pct=True)
                n_ci = _fmt_ci(metrics["newcomer_legit_success"][b]["ci95"], pct=True)
                c_ci = _fmt_ci(metrics["attack_cost_usd"][b]["ci95"], usd=True)
                ttm_ci = _fmt_ci(metrics["ttm_sec"][b]["ci95"])
                lines.append(f"| `{b}` | {t_ci} | {n_ci} | {c_ci} | {ttm_ci} |")
            lines.append("")

    if "rq4" in summary:
        lines.append("## RQ4: Adaptive / Sleeper Attacker Cost Grid")
        lines.append("")
        lines.append("| Adversary | Aging (days) | Identities | Attacker Spend (USD) | Defender Attack Cost (USD) | Attacker Cost / $ Damage |")
        lines.append("|---|---:|---:|---:|---:|---:|")
        for row in summary["rq4"]:
            lines.append(
                f"| `{row['adversary']}` | {row['aging_days']} | {row['n_identities']} | "
                f"{_fmt_ci(row['attacker_spend_usd'], usd=True)} | "
                f"{_fmt_ci(row['defender_attack_cost_usd'], usd=True)} | "
                f"{_fmt_ci(row['attacker_cost_per_damage_usd'])} |"
            )
        lines.append("")

    if "parr_bound_stats_rq2" in summary:
        lines.append("## PARR Bound Rejection Breakdown (RQ2, Fair Shared-Ledger Run)")
        lines.append("")
        lines.append("| Scope | Evaluated | Approved | Downgraded | Rej: n_T < min | Rej: delta_T | Rej: delta_U | Rej: p95 | Rej: Cost | Rej: Quota |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for sc, st in summary.get("parr_bound_stats_rq2_by_scenario", {}).items():
            lines.append(
                f"| `{sc}` | {st['evaluated']} | {st['approved']} | {st['downgraded']} | "
                f"{st['rejected_insufficient_trusted']} | {st['rejected_trusted_bound']} | "
                f"{st['rejected_untrusted_bound']} | {st['rejected_p95']} | "
                f"{st['rejected_cost']} | {st['rejected_quota']} |"
            )
        st_all = summary["parr_bound_stats_rq2"]
        lines.append(
            f"| **Total** | **{st_all['evaluated']}** | **{st_all['approved']}** | **{st_all['downgraded']}** | "
            f"**{st_all['rejected_insufficient_trusted']}** | **{st_all['rejected_trusted_bound']}** | "
            f"**{st_all['rejected_untrusted_bound']}** | **{st_all['rejected_p95']}** | "
            f"**{st_all['rejected_cost']}** | **{st_all['rejected_quota']}** |"
        )
        lines.append("")

    if "ablations" in summary:
        lines.append("## PARR Ablations")
        lines.append("")
        lines.append("| Variant | Trusted Legit Success | Newcomer Legit Success | Attack Cost (USD) | TTM (s) | Downgraded | Rej T | Rej U | Reverted | Expired |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for name, m in summary["ablations"].items():
            lines.append(
                f"| `{name}` | {_fmt_ci(m['trusted_legit_success'], pct=True)} | "
                f"{_fmt_ci(m['newcomer_legit_success'], pct=True)} | "
                f"{_fmt_ci(m['attack_cost_usd'], usd=True)} | {_fmt_ci(m['ttm_sec'])} | "
                f"{m.get('downgraded_total', 0)} | {m.get('rejected_trusted_total', 0)} | "
                f"{m.get('rejected_untrusted_total', 0)} | {m.get('reverted_total', 0)} | {m.get('expired_total', 0)} |"
            )
        lines.append("")

    if "mbar_sensitivity" in summary:
        lines.append("## m̄ Sensitivity Curve (`flash_crowd_newcomers` + A3)")
        lines.append("")
        lines.append(
            "m̄ is estimated strictly from earlier attack-free windows (never tuned on evaluation seeds). "
            "**Why m̄ barely matters here:** when `quarantine_cohort(untrusted)` is available and dominates, "
            "quarantined requests serve degraded `200 OK` responses (`ok=True`, so `k_U ≈ 0`), making "
            "`min(m̄, k_U) / (n_T + m̄)` negligible regardless of m̄. m̄ matters only for hard actions "
            "(like `throttle_tenant` without `cohort_split`), where `k_U > 0` and the cliff is "
            "`m̄* = (delta_U / (1 - delta_U)) * n_T`."
        )
        lines.append("")
        lines.append("| m̄ Multiplier | Trusted Legit Success | Newcomer Legit Success | Attack Cost (USD) | Downgrade Rate | Reverted |")
        lines.append("|---:|---:|---:|---:|---:|---:|")
        for row in summary["mbar_sensitivity"]:
            lines.append(
                f"| {row['mbar_multiplier']:.2f}× | {_fmt_ci(row['trusted_legit_success'], pct=True)} | "
                f"{_fmt_ci(row['newcomer_legit_success'], pct=True)} | "
                f"{_fmt_ci(row['attack_cost_usd'], usd=True)} | {row['downgrade_rate']*100:.1f}% | {row['reverted_total']} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Disclosures",
            "",
            "1. **Synthesized identities and attack labels:** Public serverless traces (Azure Functions 2019 / Huawei) do not provide identity histories or DoW attack labels; both are synthesized in `load-lab/scenarios.py` and `load-lab/adversaries.py`.",
            f"2. **Arrival trace source:** `{summary['workload_trace']['source']}` ({summary['workload_trace']['note']}).",
            "3. **CCV baseline:** `ccv_conformal` is our reimplementation of a split-conformal counterfactual verifier (`experiments/research/gates.py`), labelled as such.",
            "4. **Online calibration (Phase 4):** `OnlineRiskCalibrator` reports empirical risk under drift and attack; no formal coverage guarantee is claimed under adaptive adversaries.",
            "5. **Rule-based agents:** All control-plane agents (`TrafficAnalystAgent`, `FinOpsAgent`, `PlacementAgent`) are deterministic rule-based proposers with constant predicted impact estimates; no LLM or RL policy runs in the control loop.",
            "6. **Real-cloud validation:** Synthetic noise-based calibration error figures have been removed; live cloud validation is provided separately via `experiments/research/cloud_validation.py`.",
            "7. **Fair gate-baseline comparison:** All four gate-based baselines (`replay_gate`, `ccv_conformal`, `oracle_label_gate`, `parr`) receive the exact same `ProvenanceLedger` and identical candidate actions. Where attack costs match, credit belongs to the shared provenance ledger / cohort-quarantine action rather than the replay gate alone.",
            "8. **Trusted vs. `<24h` prehistory cohort in `flash_plus_stealth`:** Stratified synthetic prehistory places ~50% of `wl.trusted_legit_identities` under the 24h trust bar; `quarantine_cohort(untrusted)` routes those `<24h` accounts into the capped `quarantine-pool` (`max_concurrency=5`), where overflow causes `429` shedding. `aged_trusted_legit_success` tracks the `>=24h` cohort separately in CSVs.",
            "",
        ]
    )

    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="SpendShield PARR Research Evaluation Harness")
    parser.add_argument("--suite", choices=["rq1", "rq2", "rq3", "rq4", "ablations", "all"], default="all")
    parser.add_argument("--seeds", type=int, default=30)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2)))
    parser.add_argument("--trace", type=str, default=None)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--reuse-rq1", action="store_true")
    args = parser.parse_args()

    run_suite(
        args.suite,
        seeds=args.seeds,
        workers=args.workers,
        trace_path=args.trace,
        quick=args.quick,
        reuse_rq1=args.reuse_rq1,
    )


if __name__ == "__main__":
    main()
