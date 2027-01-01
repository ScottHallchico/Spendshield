"""Generate trade-off figure: Attack cost saved vs. newcomer success lost relative to plain_autoscaler.

Reads experiments/results/research/factorial_2x4.csv (all attack scenarios where plain_autoscaler
incurs non-zero attack cost: 15 RQ2 cells + RQ3:flash_plus_stealth) and plots every gate
(replay_gate, ccv_conformal, oracle_replay_gate, parr) with recheck=0 (hollow) and recheck=1 (filled).
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.lines as mlines

ROOT = Path(__file__).resolve().parents[2]
CSV_PATH = ROOT / "experiments" / "results" / "research" / "factorial_2x4.csv"
OUT_PATH = ROOT / "experiments" / "results" / "research" / "tradeoff_cost_vs_newcomer.png"

GATES = [
    ("replay_gate", "replay_gate", "#4e79a7", "o"),
    ("ccv_conformal", "ccv_conformal", "#59a14f", "s"),
    ("oracle_label_gate", "oracle_replay_gate", "#e15759", "^"),
    ("parr", "parr", "#f28e2b", "D"),
]


def main() -> None:
    rows = list(csv.DictReader(CSV_PATH.open(encoding="utf-8")))

    # Group by (suite, scenario, adversary, seed) -> gate, recheck
    plain_map: dict[tuple[str, str, str, int], tuple[float, float]] = {}
    cell_seed: dict[tuple[str, str, str, str, int], list[tuple[float, float]]] = defaultdict(list)

    for r in rows:
        key = (r["suite"], r["scenario"], r["adversary"], int(r["seed"]))
        nc = float(r["newcomer_legit_success"])
        cost = float(r["attack_cost_usd"])
        if r["gate"] == "plain_autoscaler":
            plain_map[key] = (nc, cost)

    # Pair each gate run with plain_autoscaler for the exact same (scenario, adversary, seed)
    scenario_gate_rc: dict[tuple[str, str, str, str, int], list[tuple[float, float]]] = defaultdict(list)
    for r in rows:
        if r["gate"] == "plain_autoscaler":
            continue
        key = (r["suite"], r["scenario"], r["adversary"], int(r["seed"]))
        p_nc, p_cost = plain_map[key]
        if p_cost <= 0.0:
            continue  # Exclude benign flash_crowd_newcomers (no attack cost to save)
        nc_lost_pp = (p_nc - float(r["newcomer_legit_success"])) * 100.0
        cost_saved_pct = (p_cost - float(r["attack_cost_usd"])) / p_cost * 100.0
        s_key = (r["suite"], r["scenario"], r["adversary"], r["gate"], int(r["recheck"]))
        scenario_gate_rc[s_key].append((nc_lost_pp, cost_saved_pct))

    # Compute per-scenario mean and overall mean across the 16 attack scenarios
    pts_by_gr: dict[tuple[str, int], list[tuple[float, float, str]]] = defaultdict(list)
    for (suite, sc, adv, gate, rc), vals in sorted(scenario_gate_rc.items()):
        m_x = sum(v[0] for v in vals) / len(vals)
        m_y = sum(v[1] for v in vals) / len(vals)
        pts_by_gr[(gate, rc)].append((m_x, m_y, f"{sc}:{adv}"))

    fig, ax = plt.subplots(figsize=(9.5, 6.2), dpi=160)
    ax.set_facecolor("#fafafa")
    ax.grid(True, linestyle="--", linewidth=0.6, color="#d0d7de", alpha=0.8, zorder=0)

    # Uniform-dropping diagonal (1 pp newcomer lost per 1% attack cost saved)
    ax.plot([0, 100], [0, 100], color="#8c959f", linestyle="-.", linewidth=0.9, alpha=0.65, zorder=1)
    ax.text(68.0, 69.5, "1:1 diagonal\n(uniform drop)", fontsize=7.5, color="#6e7781", rotation=27, ha="left", va="bottom")

    # Reference point: plain_autoscaler at (0, 0)
    ax.axhline(0.0, color="#6e7781", linewidth=0.9, zorder=1)
    ax.axvline(0.0, color="#6e7781", linewidth=0.9, zorder=1)
    ax.scatter([0.0], [0.0], marker="*", s=220, color="#111111", zorder=6)
    ax.annotate(
        "plain_autoscaler\n(0.0 pp, 0.0%)",
        xy=(0.0, 0.0),
        xytext=(-1.8, -11.5),
        fontsize=8.0,
        fontweight="bold",
        color="#111111",
        arrowprops=dict(arrowstyle="-", color="#555555", lw=0.75),
        zorder=7,
    )

    # Hand-placed non-overlapping callout positions (data coords) for all 8 (gate, rc) means
    label_pos = {
        ("replay_gate", 0): (29.5, 21.5),
        ("replay_gate", 1): (22.0, -8.2),
        ("ccv_conformal", 0): (1.8, 39.5),
        ("ccv_conformal", 1): (43.0, -8.2),
        ("oracle_label_gate", 0): (3.2, 50.0),
        ("oracle_label_gate", 1): (2.2, 27.5),
        ("parr", 0): (63.5, 52.0),
        ("parr", 1): (18.5, 11.0),
    }

    print("Mean across 16 attack scenarios (vs. plain_autoscaler):")
    for gate, label, color, marker in GATES:
        means: dict[int, tuple[float, float]] = {}
        for rc in (0, 1):
            pts = pts_by_gr[(gate, rc)]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            ax.scatter(
                xs,
                ys,
                marker=marker,
                s=34,
                facecolors=color if rc == 1 else "none",
                edgecolors=color,
                linewidths=1.0,
                alpha=0.28,
                zorder=2,
            )
            mx = sum(xs) / len(xs)
            my = sum(ys) / len(ys)
            means[rc] = (mx, my)
            print(f"  {label:19s} rc={rc}: newcomer lost = {mx:+6.2f} pp | attack cost saved = {my:+6.2f}%")

            ax.scatter(
                [mx],
                [my],
                marker=marker,
                s=155,
                facecolors=color if rc == 1 else "#ffffff",
                edgecolors=color,
                linewidths=2.0,
                zorder=5,
            )
            tx, ty = label_pos[(gate, rc)]
            ax.annotate(
                f"{label} (rc={rc})\n({mx:.1f} pp, {my:.1f}%)",
                xy=(mx, my),
                xytext=(tx, ty),
                fontsize=7.3,
                color=color,
                fontweight="bold" if rc == 1 else "normal",
                bbox=dict(boxstyle="round,pad=0.18", facecolor="#ffffff", edgecolor=color, alpha=0.88, lw=0.6),
                arrowprops=dict(arrowstyle="-", color=color, lw=0.8, alpha=0.85),
                zorder=7,
            )

        # Connect rc=0 -> rc=1 mean
        ax.annotate(
            "",
            xy=means[1],
            xytext=means[0],
            arrowprops=dict(arrowstyle="->", color=color, lw=1.4, linestyle=":", alpha=0.85, shrinkA=7, shrinkB=7),
            zorder=4,
        )

    # Highlight the standout single scenario point (flash_crowd:A6 for parr rc=1)
    for mx, my, tag in pts_by_gr[("parr", 1)]:
        if tag == "flash_crowd:A6":
            ax.annotate(
                f"parr rc=1 · flash_crowd:A6\n({mx:.1f} pp, {my:.1f}%)",
                xy=(mx, my),
                xytext=(mx + 8.5, my + 4.5),
                fontsize=7.2,
                color="#b55d10",
                bbox=dict(boxstyle="round,pad=0.18", facecolor="#ffffff", edgecolor="#b55d10", alpha=0.88, lw=0.6),
                arrowprops=dict(arrowstyle="->", color="#b55d10", lw=0.85),
                zorder=7,
            )

    ax.set_xlabel("Newcomer Legit Success Lost vs. plain_autoscaler (pp)  [lower is better]", fontsize=10.5, labelpad=8)
    ax.set_ylabel("Attack Cost Saved vs. plain_autoscaler (%)  [higher is better]", fontsize=10.5, labelpad=8)
    ax.set_title(
        "Attack Cost Saved vs. Newcomer Success Lost (16 Attack Scenarios, 30 Seeds)\n"
        "Faint markers = per-scenario means · Bold markers = overall mean · Arrows = rc=0 → rc=1",
        fontsize=11.5,
        pad=12,
    )
    ax.set_xlim(-3.5, 95.0)
    ax.set_ylim(-14.0, 108.0)

    # Compact legend
    gate_handles = [
        mlines.Line2D([], [], color=color, marker=marker, linestyle="None", markersize=7, label=label)
        for _, label, color, marker in GATES
    ]
    rc_handles = [
        mlines.Line2D([], [], color="#333333", marker="o", markerfacecolor="#ffffff", markeredgewidth=1.6, linestyle="None", markersize=7, label="rc=0 (no re-check)"),
        mlines.Line2D([], [], color="#333333", marker="o", markerfacecolor="#333333", linestyle="None", markersize=7, label="rc=1 (with re-check)"),
        mlines.Line2D([], [], color="#111111", marker="*", linestyle="None", markersize=10, label="plain_autoscaler"),
    ]
    leg1 = ax.legend(handles=gate_handles, title="Gate", loc="upper right", fontsize=8.3, title_fontsize=8.5, framealpha=0.92)
    ax.add_artist(leg1)
    ax.legend(handles=rc_handles, title="Re-check factor", loc="center right", bbox_to_anchor=(1.0, 0.56), fontsize=8.0, title_fontsize=8.3, framealpha=0.92)

    fig.tight_layout()
    fig.savefig(OUT_PATH, dpi=160)
    plt.close(fig)
    print(f"Saved {OUT_PATH}")


if __name__ == "__main__":
    main()
