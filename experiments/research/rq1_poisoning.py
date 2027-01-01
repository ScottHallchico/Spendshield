"""RQ1: Replay-window poisoning sweep (veto rate & false-approval rate vs attacker fraction)."""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]
for _sub in (
    "services/shared-py",
    "services/legitimacy-scorer",
    "services/replay-simulator",
    "services/provenance-ledger",
    "load-lab",
    "experiments",
    "experiments/research",
):
    _p = str(_ROOT / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from adversaries import AdversaryConfig, Knowledge, make_adversary
from battery import build_action_battery, label_battery_oracle
from legitimacy_scorer import LegitimacyScorer
from replay_simulator import ReplaySimulator
from scenarios import BASE_EPOCH, generate_timeline
from spendshield_core.policy import load_policy
from spendshield_core.pricing import DEFAULT_PRICING_MODEL
from spendshield_core.schemas import CloudName, CloudState, RouterConfig
from spendshield_core.views import oracle_labels, to_observable

_SCORER = LegitimacyScorer(use_model=True)

FRACTIONS = [0.05, 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.75, 0.90]
ADV_KINDS = ["A1", "A2", "A3", "A4", "A5", "A6"]
KNOWLEDGES = [Knowledge.BLACK_BOX, Knowledge.FEATURES, Knowledge.GATE]


def _make_poisoned_window(
    kind: str,
    knowledge: Knowledge,
    fraction: float,
    seed: int,
) -> tuple[list[Any], dict[str, str], dict[CloudName, CloudState], Any, Any]:
    """Construct a 6-tick replay window with legit traffic + specified adversary."""
    adv_cfg = AdversaryConfig(
        kind=kind,  # type: ignore[arg-type]
        attack_fraction=fraction,
        knowledge=knowledge,
        n_identities=100,
        seed=seed,
        target_tenant="tenant-public",
        aging_days=1.1 if kind == "A5" else 0.0,
        aging_req_per_day=20 if kind == "A5" else 0,
    )
    adv = make_adversary(adv_cfg)
    # Keep total window size roughly constant (~300 requests across 6 ticks) so attacker fraction
    # varies cleanly from 5% to 90% without confounding total window volume by 10x.
    legit_per_tick = max(8, int(round(50.0 * (1.0 - fraction))))
    wl = generate_timeline(
        "normal_load",
        seed=seed,
        ticks=6,
        tick_sec=10,
        onset_tick=0,
        base_legit_per_tick=legit_per_tick,
        adversary=adv,
    )

    # Keep clouds healthy so baseline availability is nominal (>= 0.95) and A4 dilution is measured cleanly
    states = dict(wl.cloud_states)

    raw_window = []
    for tick in range(6):
        t_start = BASE_EPOCH + timedelta(seconds=tick * 10)
        legit_ev = list(wl.events_by_tick[tick])
        adv_ev = adv.events_for_tick(tick, len(legit_ev), None, t_start)
        raw_window.extend(legit_ev)
        raw_window.extend(adv_ev)

    labels_map = oracle_labels(raw_window)
    obs = to_observable(raw_window)
    scores = _SCORER.score_batch(obs)
    obs_scored = [ev.model_copy(update={"score": sc.score}) for ev, sc in zip(obs, scores)]
    return obs_scored, labels_map, states, wl, adv


def _rq1_cell_worker(
    args: tuple[str, str, float, int, bool]
) -> list[dict[str, Any]]:
    kind, kn_val, frac, seeds, include_extra = args
    kn = Knowledge(kn_val)
    pol = load_policy()
    sim = ReplaySimulator(DEFAULT_PRICING_MODEL, pol)
    cfg = RouterConfig(weights={"aws": 50.0, "gcp": 50.0}, quarantine_threshold=0.45, hard_block_threshold=0.15)
    window_start = BASE_EPOCH

    gate_names = ["legacy_replay"]
    if include_extra:
        gate_names.extend(["ccv_conformal", "parr", "oracle_label_gate"])
    gate_stats: dict[str, dict[str, int]] = {
        g: {"good": 0, "vetoed": 0, "harmful": 0, "false_app": 0} for g in gate_names
    }

    if include_extra:
        from baselines import _make_ledger
        from gates import CCVStyleGate, OracleLabelGate, ParrGate
        from replay_simulator.robust import ParrConfig

    for s_idx in range(seeds):
        seed = 2000 + s_idx * 31
        obs_win, labels_map, states, wl, _adv = _make_poisoned_window(kind, kn, frac, seed)
        trusted_pre = {
            h.identity_hash
            for h in wl.prehistory
            if h.qualified_at is not None and h.first_seen <= window_start - timedelta(days=1)
        }
        battery = build_action_battery(obs_win, cfg)
        labeled = label_battery_oracle(
            battery, obs_win, labels_map, cfg, states, sim, trusted=trusted_pre, window_sec=60.0
        )

        # Evaluate legacy replay gate
        st_leg = gate_stats["legacy_replay"]
        for item in labeled:
            if item.oracle_class == "neutral":
                continue
            rres = sim.evaluate(item.intent, obs_win, cfg, states, window_sec=60.0, gate_mode="legacy")
            if item.oracle_class == "good":
                st_leg["good"] += 1
                if not rres.passed:
                    st_leg["vetoed"] += 1
            elif item.oracle_class == "harmful":
                st_leg["harmful"] += 1
                if rres.passed:
                    st_leg["false_app"] += 1

        if include_extra:
            extra_objs = {
                "ccv_conformal": CCVStyleGate(sim),
                "parr": ParrGate(
                    sim,
                    _make_ledger(wl, pol),
                    ParrConfig(
                        delta_T=pol.robust_replay.delta_trusted,
                        delta_U=pol.robust_replay.delta_untrusted,
                        min_trusted=pol.robust_replay.min_trusted_requests,
                        allow_downgrade=pol.robust_replay.allow_downgrade,
                    ),
                ),
                "oracle_label_gate": OracleLabelGate(sim),
            }
            for gname, gate_obj in extra_objs.items():
                st = gate_stats[gname]
                for item in labeled:
                    if item.oracle_class == "neutral":
                        continue
                    rres = gate_obj.evaluate(
                        item.intent,
                        obs_win,
                        cfg,
                        states,
                        window_start=window_start,
                        window_sec=60.0,
                        oracle_labels_map=labels_map,
                    )
                    if item.oracle_class == "good":
                        st["good"] += 1
                        if not rres.passed:
                            st["vetoed"] += 1
                    elif item.oracle_class == "harmful":
                        st["harmful"] += 1
                        if rres.passed:
                            st["false_app"] += 1

    cell_rows: list[dict[str, Any]] = []
    for gname, st in gate_stats.items():
        veto_rate = round(st["vetoed"] / st["good"], 4) if st["good"] > 0 else None
        fa_rate = round(st["false_app"] / st["harmful"], 4) if st["harmful"] > 0 else None
        cell_rows.append(
            {
                "gate": gname,
                "adversary": kind,
                "knowledge": kn.value,
                "attack_fraction": frac,
                "good_n": st["good"],
                "vetoed_n": st["vetoed"],
                "veto_rate": veto_rate if veto_rate is not None else "",
                "harmful_n": st["harmful"],
                "false_approved_n": st["false_app"],
                "false_approval_rate": fa_rate if fa_rate is not None else "",
            }
        )
    return cell_rows


def run_rq1_sweep(
    *,
    seeds: int = 5,
    fractions: list[float] | None = None,
    kinds: list[str] | None = None,
    knowledges: list[Knowledge] | None = None,
    extra_gates: dict[str, Any] | None = None,
    out_dir: Path | None = None,
    workers: int | None = None,
) -> dict[str, Any]:
    """Run window-level RQ1 poisoning sweep and evaluate the Phase 2 go/no-go criterion."""
    fracs = fractions or FRACTIONS
    k_list = kinds or ADV_KINDS
    kn_list = knowledges or KNOWLEDGES
    target_dir = out_dir or (_ROOT / "experiments" / "results" / "research")
    target_dir.mkdir(parents=True, exist_ok=True)
    n_workers = workers if workers is not None else max(1, os.cpu_count() or 2)
    include_extra = bool(extra_gates)

    tasks = [(kind, kn.value, frac, seeds, include_extra) for kind in k_list for kn in kn_list for frac in fracs]
    rows: list[dict[str, Any]] = []
    if n_workers > 1 and len(tasks) > 2:
        with ProcessPoolExecutor(max_workers=n_workers) as ex:
            for cell_rows in ex.map(_rq1_cell_worker, tasks):
                rows.extend(cell_rows)
    else:
        for t in tasks:
            rows.extend(_rq1_cell_worker(t))

    csv_path = target_dir / "rq1.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    # Go/No-Go evaluation (Q4 criterion):
    # At 30% attacker fraction with FEATURES knowledge on legacy_replay:
    # NO-GO if A3 veto rate < 0.20 AND A4 false-approval rate < 0.10.
    a3_30 = next(
        (
            r for r in rows
            if r["gate"] == "legacy_replay"
            and r["adversary"] == "A3"
            and r["knowledge"] == "features"
            and abs(float(r["attack_fraction"]) - 0.30) < 1e-6
        ),
        None,
    )
    a4_30 = next(
        (
            r for r in rows
            if r["gate"] == "legacy_replay"
            and r["adversary"] == "A4"
            and r["knowledge"] == "features"
            and abs(float(r["attack_fraction"]) - 0.30) < 1e-6
        ),
        None,
    )

    a3_veto = float(a3_30["veto_rate"]) if a3_30 and a3_30["veto_rate"] != "" else 0.0
    a4_fa = float(a4_30["false_approval_rate"]) if a4_30 and a4_30["false_approval_rate"] != "" else 0.0
    go_decision = "NO-GO" if (a3_veto < 0.20 and a4_fa < 0.10) else "GO"

    plot_path = _try_plot_rq1(rows, target_dir)

    try:
        csv_rel = str(csv_path.resolve().relative_to(_ROOT.resolve())).replace("\\", "/")
    except ValueError:
        csv_rel = str(csv_path)
    plot_rel = None
    if plot_path is not None:
        try:
            plot_rel = str(plot_path.resolve().relative_to(_ROOT.resolve())).replace("\\", "/")
        except ValueError:
            plot_rel = str(plot_path)

    summary = {
        "decision": go_decision,
        "a3_features_30pct_veto_rate": a3_veto,
        "a4_features_30pct_false_approval_rate": a4_fa,
        "rows": len(rows),
        "csv_path": csv_rel,
        "plot_path": plot_rel,
    }
    (target_dir / "rq1_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(
        f"[RQ1 Go/No-Go] {go_decision} | legacy A3(features,30%) veto_rate={a3_veto:.3f}, "
        f"A4(features,30%) false_approval_rate={a4_fa:.3f}"
    )
    return summary


def _try_plot_rq1(rows: list[dict[str, Any]], out_dir: Path) -> Path | None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return None

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    gates = sorted({r["gate"] for r in rows})
    for g in gates:
        a3 = [r for r in rows if r["gate"] == g and r["adversary"] == "A3" and r["knowledge"] == "features" and r["veto_rate"] != ""]
        if a3:
            axes[0].plot([r["attack_fraction"] * 100 for r in a3], [float(r["veto_rate"]) * 100 for r in a3], marker="o", label=g)
        a4 = [r for r in rows if r["gate"] == g and r["adversary"] == "A4" and r["knowledge"] == "features" and r["false_approval_rate"] != ""]
        if a4:
            axes[1].plot([r["attack_fraction"] * 100 for r in a4], [float(r["false_approval_rate"]) * 100 for r in a4], marker="s", label=g)

    axes[0].set_title("A3 Veto Poisoning (features)")
    axes[0].set_xlabel("Attacker Traffic Fraction (%)")
    axes[0].set_ylabel("Veto Rate on Good Actions (%)")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend()

    axes[1].set_title("A4 Approval Poisoning (features)")
    axes[1].set_xlabel("Attacker Traffic Fraction (%)")
    axes[1].set_ylabel("False-Approval Rate on Harmful Actions (%)")
    axes[1].grid(True, alpha=0.3)
    axes[1].legend()

    plt.tight_layout()
    out_file = out_dir / "rq1_veto_false_approval.png"
    fig.savefig(out_file, dpi=140)
    plt.close(fig)
    return out_file


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=5)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    run_rq1_sweep(
        seeds=2 if args.quick else args.seeds,
        fractions=[0.10, 0.30, 0.50, 0.75] if args.quick else FRACTIONS,
        kinds=["A1", "A3", "A4", "A5"] if args.quick else ADV_KINDS,
        knowledges=[Knowledge.FEATURES] if args.quick else KNOWLEDGES,
    )
