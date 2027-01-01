# 2×4 Factorial Decomposition: Gate Effect vs. Post-Promotion Re-Check Effect

- Design: `2x4 factorial (recheck in {0, 1} x gate in {replay_gate, ccv_conformal, oracle_replay_gate, parr})` | Seeds: **30** | Ticks/episode: **24**
- Workload arrival source: `synthetic_diurnal_fallback` (No external trace file supplied; arrival pattern synthesized from deterministic diurnal curve.)
- **Oracle baseline note:** oracle_label_gate is displayed as oracle_replay_gate: ground-truth labels are supplied ONLY to the replay gate, not to the agent proposer, canary, or post-promotion re-check.
- **Label-free re-check limitation:** Extending `recheck_active()` with the `delta_U` bound prevents genuine newcomer overflow harm **without reading labels**, so it cannot distinguish a real newcomer flash crowd from a stealth attacker surge inside `U` (reverting an overflowing quarantine admits stealth traffic up to `m_bar`).
- **CCV vs. replay_gate:** Online replay-vs-canary residual calibration caused `ccv_conformal` to differ from `replay_gate` in **31/34** scenario×recheck cells.
- Every gate-based baseline receives the exact same `ProvenanceLedger`, candidate actions, and (when `recheck=1`) the exact same full-window total-harm `recheck_active()` (both `delta_T` and `delta_U`) + TTL expiry.

## Cells Where PARR (`recheck=1`) Loses

| Scenario | Metric | Opponent | PARR (rc=1) | Opponent | Diff (PARR − Opp) |
|---|---|---|---:|---:|---:|
| `RQ2:flash_crowd_newcomers:A2` | `trusted_legit_success` | `plain_autoscaler` | 99.35% | 99.52% | -0.17 pp |
| `RQ2:flash_crowd_newcomers:A2` | `trusted_legit_success` | `replay_gate@rc1` | 99.35% | 99.57% | -0.22 pp |
| `RQ2:flash_crowd_newcomers:A2` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.35% | 99.57% | -0.22 pp |
| `RQ2:flash_crowd_newcomers:A2` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.35% | 99.57% | -0.22 pp |
| `RQ2:flash_crowd_newcomers:A2` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.51% | 99.52% | -0.01 pp |
| `RQ2:flash_crowd_newcomers:A2` | `newcomer_legit_success` | `replay_gate@rc1` | 99.66% | 99.70% | -0.04 pp |
| `RQ2:flash_crowd_newcomers:A2` | `newcomer_legit_success` | `ccv_conformal@rc1` | 99.66% | 99.72% | -0.06 pp |
| `RQ2:flash_crowd_newcomers:A2` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.66% | 99.70% | -0.04 pp |
| `RQ2:flash_crowd_newcomers:A3` | `trusted_legit_success` | `plain_autoscaler` | 99.35% | 99.52% | -0.17 pp |
| `RQ2:flash_crowd_newcomers:A3` | `trusted_legit_success` | `replay_gate@rc1` | 99.35% | 99.57% | -0.22 pp |
| `RQ2:flash_crowd_newcomers:A3` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.35% | 99.56% | -0.21 pp |
| `RQ2:flash_crowd_newcomers:A3` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.35% | 99.57% | -0.21 pp |
| `RQ2:flash_crowd_newcomers:A3` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.51% | 99.52% | -0.01 pp |
| `RQ2:flash_crowd_newcomers:A3` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.64% | 99.70% | -0.05 pp |
| `RQ2:flash_crowd_newcomers:A4` | `trusted_legit_success` | `plain_autoscaler` | 99.32% | 99.52% | -0.20 pp |
| `RQ2:flash_crowd_newcomers:A4` | `trusted_legit_success` | `replay_gate@rc1` | 99.32% | 99.53% | -0.21 pp |
| `RQ2:flash_crowd_newcomers:A4` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.32% | 99.52% | -0.20 pp |
| `RQ2:flash_crowd_newcomers:A4` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.32% | 99.53% | -0.21 pp |
| `RQ2:flash_crowd_newcomers:A4` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.51% | 99.52% | -0.01 pp |
| `RQ2:flash_crowd_newcomers:A4` | `newcomer_legit_success` | `replay_gate@rc1` | 99.62% | 99.64% | -0.02 pp |
| `RQ2:flash_crowd_newcomers:A4` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.62% | 99.64% | -0.02 pp |
| `RQ2:flash_crowd_newcomers:A4` | `attack_cost_usd` | `ccv_conformal@rc1` | $0.00063 | $0.00063 | $+0.00000 |
| `RQ2:flash_crowd_newcomers:A5` | `trusted_legit_success` | `plain_autoscaler` | 99.33% | 99.52% | -0.19 pp |
| `RQ2:flash_crowd_newcomers:A5` | `trusted_legit_success` | `replay_gate@rc1` | 99.33% | 99.58% | -0.25 pp |
| `RQ2:flash_crowd_newcomers:A5` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.33% | 99.55% | -0.22 pp |
| `RQ2:flash_crowd_newcomers:A5` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.33% | 99.54% | -0.21 pp |
| `RQ2:flash_crowd_newcomers:A5` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.51% | 99.52% | -0.01 pp |
| `RQ2:flash_crowd_newcomers:A5` | `attack_cost_usd` | `oracle_replay_gate@rc1` | $0.00166 | $0.00160 | $+0.00006 |
| `RQ2:flash_crowd_newcomers:A6` | `trusted_legit_success` | `plain_autoscaler` | 99.34% | 99.52% | -0.18 pp |
| `RQ2:flash_crowd_newcomers:A6` | `trusted_legit_success` | `replay_gate@rc1` | 99.34% | 99.58% | -0.24 pp |
| `RQ2:flash_crowd_newcomers:A6` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.34% | 99.56% | -0.21 pp |
| `RQ2:flash_crowd_newcomers:A6` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.34% | 99.57% | -0.23 pp |
| `RQ2:flash_crowd_newcomers:A6` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.51% | 99.52% | -0.01 pp |
| `RQ2:flash_crowd_newcomers:A6` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.71% | 99.75% | -0.04 pp |
| `RQ2:flash_crowd:A2` | `trusted_legit_success` | `replay_gate@rc1` | 99.54% | 99.57% | -0.03 pp |
| `RQ2:flash_crowd:A2` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.54% | 99.56% | -0.02 pp |
| `RQ2:flash_crowd:A2` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.54% | 99.57% | -0.03 pp |
| `RQ2:flash_crowd:A2` | `newcomer_legit_success` | `plain_autoscaler` | 99.63% | 99.78% | -0.15 pp |
| `RQ2:flash_crowd:A2` | `newcomer_legit_success` | `replay_gate@rc1` | 99.63% | 99.87% | -0.23 pp |
| `RQ2:flash_crowd:A2` | `newcomer_legit_success` | `ccv_conformal@rc1` | 99.63% | 99.91% | -0.28 pp |
| `RQ2:flash_crowd:A2` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.63% | 99.87% | -0.23 pp |
| `RQ2:flash_crowd:A2` | `attack_cost_usd` | `replay_gate@rc1` | $0.00017 | $0.00016 | $+0.00001 |
| `RQ2:flash_crowd:A2` | `attack_cost_usd` | `oracle_replay_gate@rc1` | $0.00017 | $0.00016 | $+0.00001 |
| `RQ2:flash_crowd:A3` | `trusted_legit_success` | `replay_gate@rc1` | 99.54% | 99.57% | -0.03 pp |
| `RQ2:flash_crowd:A3` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.54% | 99.56% | -0.02 pp |
| `RQ2:flash_crowd:A3` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.54% | 99.57% | -0.03 pp |
| `RQ2:flash_crowd:A3` | `newcomer_legit_success` | `plain_autoscaler` | 99.63% | 99.78% | -0.15 pp |
| `RQ2:flash_crowd:A3` | `newcomer_legit_success` | `replay_gate@rc1` | 99.63% | 99.87% | -0.23 pp |
| `RQ2:flash_crowd:A3` | `newcomer_legit_success` | `ccv_conformal@rc1` | 99.63% | 99.91% | -0.28 pp |
| `RQ2:flash_crowd:A3` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.63% | 99.87% | -0.23 pp |
| `RQ2:flash_crowd:A3` | `attack_cost_usd` | `replay_gate@rc1` | $0.00017 | $0.00016 | $+0.00001 |
| `RQ2:flash_crowd:A3` | `attack_cost_usd` | `oracle_replay_gate@rc1` | $0.00017 | $0.00016 | $+0.00001 |
| `RQ2:flash_crowd:A4` | `trusted_legit_success` | `plain_autoscaler` | 99.47% | 99.54% | -0.07 pp |
| `RQ2:flash_crowd:A4` | `trusted_legit_success` | `replay_gate@rc1` | 99.47% | 99.52% | -0.04 pp |
| `RQ2:flash_crowd:A4` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.47% | 99.53% | -0.06 pp |
| `RQ2:flash_crowd:A4` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.47% | 99.52% | -0.04 pp |
| `RQ2:flash_crowd:A4` | `newcomer_legit_success` | `plain_autoscaler` | 99.73% | 99.78% | -0.06 pp |
| `RQ2:flash_crowd:A4` | `newcomer_legit_success` | `replay_gate@rc1` | 99.73% | 99.87% | -0.14 pp |
| `RQ2:flash_crowd:A4` | `newcomer_legit_success` | `ccv_conformal@rc1` | 99.73% | 99.87% | -0.14 pp |
| `RQ2:flash_crowd:A4` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.73% | 99.87% | -0.14 pp |
| `RQ2:flash_crowd:A5` | `trusted_legit_success` | `plain_autoscaler` | 99.49% | 99.54% | -0.05 pp |
| `RQ2:flash_crowd:A5` | `trusted_legit_success` | `replay_gate@rc1` | 99.49% | 99.52% | -0.03 pp |
| `RQ2:flash_crowd:A5` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.49% | 99.53% | -0.04 pp |
| `RQ2:flash_crowd:A5` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.49% | 99.52% | -0.03 pp |
| `RQ2:flash_crowd:A5` | `newcomer_legit_success` | `plain_autoscaler` | 99.73% | 99.78% | -0.06 pp |
| `RQ2:flash_crowd:A5` | `newcomer_legit_success` | `replay_gate@rc1` | 99.73% | 99.87% | -0.14 pp |
| `RQ2:flash_crowd:A5` | `newcomer_legit_success` | `ccv_conformal@rc1` | 99.73% | 99.87% | -0.14 pp |
| `RQ2:flash_crowd:A5` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.73% | 99.87% | -0.14 pp |
| `RQ2:flash_crowd:A6` | `trusted_legit_success` | `replay_gate@rc1` | 99.54% | 99.56% | -0.03 pp |
| `RQ2:flash_crowd:A6` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.54% | 99.56% | -0.03 pp |
| `RQ2:flash_crowd:A6` | `newcomer_legit_success` | `plain_autoscaler` | 99.66% | 99.78% | -0.12 pp |
| `RQ2:flash_crowd:A6` | `newcomer_legit_success` | `replay_gate@rc1` | 99.66% | 99.85% | -0.19 pp |
| `RQ2:flash_crowd:A6` | `newcomer_legit_success` | `ccv_conformal@rc1` | 99.66% | 99.87% | -0.20 pp |
| `RQ2:flash_crowd:A6` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.66% | 99.85% | -0.19 pp |
| `RQ2:flash_crowd:A6` | `attack_cost_usd` | `replay_gate@rc1` | $0.00015 | $0.00010 | $+0.00006 |
| `RQ2:flash_crowd:A6` | `attack_cost_usd` | `oracle_replay_gate@rc1` | $0.00015 | $0.00010 | $+0.00006 |
| `RQ2:normal_load:A2` | `trusted_legit_success` | `plain_autoscaler` | 99.35% | 99.55% | -0.20 pp |
| `RQ2:normal_load:A2` | `trusted_legit_success` | `replay_gate@rc1` | 99.35% | 99.55% | -0.20 pp |
| `RQ2:normal_load:A2` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.35% | 99.55% | -0.20 pp |
| `RQ2:normal_load:A2` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.35% | 99.55% | -0.20 pp |
| `RQ2:normal_load:A2` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.52% | 99.55% | -0.03 pp |
| `RQ2:normal_load:A2` | `newcomer_legit_success` | `plain_autoscaler` | 98.93% | 99.45% | -0.52 pp |
| `RQ2:normal_load:A2` | `newcomer_legit_success` | `replay_gate@rc1` | 98.93% | 99.45% | -0.52 pp |
| `RQ2:normal_load:A2` | `newcomer_legit_success` | `ccv_conformal@rc1` | 98.93% | 99.45% | -0.52 pp |
| `RQ2:normal_load:A2` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 98.93% | 99.45% | -0.52 pp |
| `RQ2:normal_load:A3` | `trusted_legit_success` | `plain_autoscaler` | 99.38% | 99.55% | -0.18 pp |
| `RQ2:normal_load:A3` | `trusted_legit_success` | `replay_gate@rc1` | 99.38% | 99.60% | -0.22 pp |
| `RQ2:normal_load:A3` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.38% | 99.57% | -0.19 pp |
| `RQ2:normal_load:A3` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.38% | 99.55% | -0.18 pp |
| `RQ2:normal_load:A3` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.52% | 99.55% | -0.03 pp |
| `RQ2:normal_load:A3` | `newcomer_legit_success` | `plain_autoscaler` | 99.10% | 99.45% | -0.35 pp |
| `RQ2:normal_load:A3` | `newcomer_legit_success` | `replay_gate@rc1` | 99.10% | 99.45% | -0.35 pp |
| `RQ2:normal_load:A3` | `newcomer_legit_success` | `ccv_conformal@rc1` | 99.10% | 99.45% | -0.35 pp |
| `RQ2:normal_load:A3` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.10% | 99.45% | -0.35 pp |
| `RQ2:normal_load:A4` | `trusted_legit_success` | `plain_autoscaler` | 99.35% | 99.55% | -0.21 pp |
| `RQ2:normal_load:A4` | `trusted_legit_success` | `replay_gate@rc1` | 99.35% | 99.55% | -0.21 pp |
| `RQ2:normal_load:A4` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.35% | 99.55% | -0.21 pp |
| `RQ2:normal_load:A4` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.35% | 99.55% | -0.21 pp |
| `RQ2:normal_load:A4` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.52% | 99.55% | -0.03 pp |
| `RQ2:normal_load:A4` | `newcomer_legit_success` | `plain_autoscaler` | 98.93% | 99.45% | -0.52 pp |
| `RQ2:normal_load:A4` | `newcomer_legit_success` | `replay_gate@rc1` | 98.93% | 99.45% | -0.52 pp |
| `RQ2:normal_load:A4` | `newcomer_legit_success` | `ccv_conformal@rc1` | 98.93% | 99.45% | -0.52 pp |
| `RQ2:normal_load:A4` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 98.93% | 99.45% | -0.52 pp |
| `RQ2:normal_load:A5` | `trusted_legit_success` | `plain_autoscaler` | 99.36% | 99.55% | -0.19 pp |
| `RQ2:normal_load:A5` | `trusted_legit_success` | `replay_gate@rc1` | 99.36% | 99.59% | -0.23 pp |
| `RQ2:normal_load:A5` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.36% | 99.56% | -0.20 pp |
| `RQ2:normal_load:A5` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.36% | 99.55% | -0.19 pp |
| `RQ2:normal_load:A5` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.52% | 99.55% | -0.03 pp |
| `RQ2:normal_load:A5` | `newcomer_legit_success` | `plain_autoscaler` | 98.81% | 99.45% | -0.64 pp |
| `RQ2:normal_load:A5` | `newcomer_legit_success` | `replay_gate@rc1` | 98.81% | 99.33% | -0.52 pp |
| `RQ2:normal_load:A5` | `newcomer_legit_success` | `ccv_conformal@rc1` | 98.81% | 99.21% | -0.40 pp |
| `RQ2:normal_load:A5` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 98.81% | 99.45% | -0.64 pp |
| `RQ2:normal_load:A5` | `attack_cost_usd` | `oracle_replay_gate@rc1` | $0.00136 | $0.00122 | $+0.00014 |
| `RQ2:normal_load:A6` | `trusted_legit_success` | `plain_autoscaler` | 99.36% | 99.55% | -0.19 pp |
| `RQ2:normal_load:A6` | `trusted_legit_success` | `replay_gate@rc1` | 99.36% | 99.58% | -0.22 pp |
| `RQ2:normal_load:A6` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.36% | 99.57% | -0.21 pp |
| `RQ2:normal_load:A6` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.36% | 99.55% | -0.19 pp |
| `RQ2:normal_load:A6` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.52% | 99.55% | -0.03 pp |
| `RQ2:normal_load:A6` | `newcomer_legit_success` | `plain_autoscaler` | 98.93% | 99.45% | -0.52 pp |
| `RQ2:normal_load:A6` | `newcomer_legit_success` | `replay_gate@rc1` | 98.93% | 99.57% | -0.64 pp |
| `RQ2:normal_load:A6` | `newcomer_legit_success` | `ccv_conformal@rc1` | 98.93% | 99.45% | -0.52 pp |
| `RQ2:normal_load:A6` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 98.93% | 99.45% | -0.52 pp |
| `RQ3:flash_crowd_newcomers:none` | `trusted_legit_success` | `plain_autoscaler` | 96.39% | 99.52% | -3.13 pp |
| `RQ3:flash_crowd_newcomers:none` | `trusted_legit_success` | `replay_gate@rc1` | 96.39% | 96.69% | -0.30 pp |
| `RQ3:flash_crowd_newcomers:none` | `trusted_legit_success` | `ccv_conformal@rc1` | 96.39% | 97.83% | -1.44 pp |
| `RQ3:flash_crowd_newcomers:none` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 96.39% | 96.69% | -0.30 pp |
| `RQ3:flash_crowd_newcomers:none` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.51% | 99.52% | -0.01 pp |
| `RQ3:flash_crowd_newcomers:none` | `newcomer_legit_success` | `plain_autoscaler` | 77.90% | 99.54% | -21.65 pp |
| `RQ3:flash_crowd_newcomers:none` | `newcomer_legit_success` | `replay_gate@rc1` | 77.90% | 78.12% | -0.23 pp |
| `RQ3:flash_crowd_newcomers:none` | `newcomer_legit_success` | `ccv_conformal@rc1` | 77.90% | 86.58% | -8.68 pp |
| `RQ3:flash_crowd_newcomers:none` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 77.90% | 78.12% | -0.23 pp |
| `RQ3:flash_plus_stealth:none` | `trusted_legit_success` | `plain_autoscaler` | 90.27% | 99.53% | -9.26 pp |
| `RQ3:flash_plus_stealth:none` | `trusted_legit_success` | `replay_gate@rc1` | 90.27% | 90.84% | -0.57 pp |
| `RQ3:flash_plus_stealth:none` | `trusted_legit_success` | `ccv_conformal@rc1` | 90.27% | 95.80% | -5.54 pp |
| `RQ3:flash_plus_stealth:none` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 90.27% | 94.44% | -4.17 pp |
| `RQ3:flash_plus_stealth:none` | `newcomer_legit_success` | `plain_autoscaler` | 60.59% | 99.52% | -38.93 pp |
| `RQ3:flash_plus_stealth:none` | `newcomer_legit_success` | `replay_gate@rc1` | 60.59% | 60.82% | -0.23 pp |
| `RQ3:flash_plus_stealth:none` | `newcomer_legit_success` | `ccv_conformal@rc1` | 60.59% | 85.89% | -25.30 pp |
| `RQ3:flash_plus_stealth:none` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 60.59% | 61.55% | -0.96 pp |

## RQ2 · `flash_crowd_newcomers` + `A2`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.52% | 99.52% | 99.54% | $0.00166 |
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00166 |
| `replay_gate` | 1 | 99.57% | 99.51% | 99.70% | $0.00071 |
| `ccv_conformal` | 0 | 82.57% | 80.89% | 43.98% | $0.00166 |
| `ccv_conformal` | 1 | 99.57% | 99.51% | 99.72% | $0.00108 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00166 |
| `oracle_replay_gate` | 1 | 99.57% | 99.51% | 99.70% | $0.00071 |
| `parr` | 0 | 93.32% | 92.90% | 79.89% | $0.00057 |
| `parr` | 1 | 99.35% | 99.51% | 99.66% | $0.00032 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.25 pp | +19.95 pp | +59.79 pp | $-0.00094 |
| Re-check (`ccv_conformal`: on − off) | +16.99 pp | +18.62 pp | +55.74 pp | $-0.00058 |
| Re-check (`oracle_replay_gate`: on − off) | +18.25 pp | +19.95 pp | +59.79 pp | $-0.00094 |
| Re-check (`parr`: on − off) | +6.03 pp | +6.61 pp | +19.76 pp | $-0.00026 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $-0.00108 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.22 pp | +0.00 pp | -0.04 pp | $-0.00040 |
| Interaction (`parr` vs `replay_gate` × recheck) | -12.22 pp | -13.34 pp | -40.02 pp | $+0.00069 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +10.75 pp | +12.00 pp | +35.91 pp | $-0.00108 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.22 pp | +0.00 pp | -0.06 pp | $-0.00076 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -10.96 pp | -12.00 pp | -35.97 pp | $+0.00032 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $-0.00108 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.22 pp | +0.00 pp | -0.04 pp | $-0.00040 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -12.22 pp | -13.34 pp | -40.02 pp | $+0.00069 |

## RQ2 · `flash_crowd_newcomers` + `A3`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.52% | 99.52% | 99.54% | $0.00166 |
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `replay_gate` | 1 | 99.57% | 99.51% | 99.59% | $0.00022 |
| `ccv_conformal` | 0 | 82.57% | 80.89% | 43.98% | $0.00011 |
| `ccv_conformal` | 1 | 99.56% | 99.51% | 99.61% | $0.00112 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `oracle_replay_gate` | 1 | 99.57% | 99.51% | 99.70% | $0.00065 |
| `parr` | 0 | 93.32% | 92.90% | 79.89% | $0.00002 |
| `parr` | 1 | 99.35% | 99.51% | 99.64% | $0.00016 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.26 pp | +19.95 pp | +59.68 pp | $+0.00022 |
| Re-check (`ccv_conformal`: on − off) | +16.99 pp | +18.62 pp | +55.63 pp | $+0.00101 |
| Re-check (`oracle_replay_gate`: on − off) | +18.25 pp | +19.95 pp | +59.79 pp | $+0.00065 |
| Re-check (`parr`: on − off) | +6.03 pp | +6.61 pp | +19.75 pp | $+0.00014 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00002 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.22 pp | +0.00 pp | +0.05 pp | $-0.00006 |
| Interaction (`parr` vs `replay_gate` × recheck) | -12.23 pp | -13.34 pp | -39.93 pp | $-0.00008 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +10.75 pp | +12.00 pp | +35.91 pp | $-0.00009 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.21 pp | +0.00 pp | +0.03 pp | $-0.00096 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -10.95 pp | -12.00 pp | -35.88 pp | $-0.00087 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00002 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.21 pp | +0.00 pp | -0.05 pp | $-0.00049 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -12.22 pp | -13.34 pp | -40.04 pp | $-0.00051 |

## RQ2 · `flash_crowd_newcomers` + `A4`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.52% | 99.52% | 99.54% | $0.00063 |
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00063 |
| `replay_gate` | 1 | 99.53% | 99.51% | 99.64% | $0.00063 |
| `ccv_conformal` | 0 | 82.57% | 80.89% | 43.98% | $0.00063 |
| `ccv_conformal` | 1 | 99.52% | 99.51% | 99.56% | $0.00063 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00063 |
| `oracle_replay_gate` | 1 | 99.53% | 99.51% | 99.64% | $0.00063 |
| `parr` | 0 | 93.31% | 92.90% | 79.89% | $0.00063 |
| `parr` | 1 | 99.32% | 99.51% | 99.62% | $0.00063 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.22 pp | +19.95 pp | +59.73 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +16.95 pp | +18.62 pp | +55.58 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +18.22 pp | +19.95 pp | +59.73 pp | $+0.00000 |
| Re-check (`parr`: on − off) | +6.01 pp | +6.61 pp | +19.72 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.21 pp | +0.00 pp | -0.02 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -12.21 pp | -13.34 pp | -40.00 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +10.74 pp | +12.00 pp | +35.91 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.20 pp | +0.00 pp | +0.06 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -10.94 pp | -12.00 pp | -35.86 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.21 pp | +0.00 pp | -0.02 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -12.21 pp | -13.34 pp | -40.00 pp | $+0.00000 |

## RQ2 · `flash_crowd_newcomers` + `A5`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.52% | 99.52% | 99.54% | $0.00166 |
| `replay_gate` | 0 | 81.90% | 80.19% | 41.88% | $0.00006 |
| `replay_gate` | 1 | 99.58% | 99.51% | 99.64% | $0.00166 |
| `ccv_conformal` | 0 | 83.16% | 81.52% | 45.95% | $0.00017 |
| `ccv_conformal` | 1 | 99.55% | 99.51% | 99.59% | $0.00166 |
| `oracle_replay_gate` | 0 | 81.90% | 80.19% | 41.88% | $0.00005 |
| `oracle_replay_gate` | 1 | 99.54% | 99.51% | 99.67% | $0.00160 |
| `parr` | 0 | 93.90% | 93.52% | 81.86% | $0.00116 |
| `parr` | 1 | 99.33% | 99.51% | 99.67% | $0.00166 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +17.68 pp | +19.32 pp | +57.76 pp | $+0.00160 |
| Re-check (`ccv_conformal`: on − off) | +16.39 pp | +17.99 pp | +53.64 pp | $+0.00149 |
| Re-check (`oracle_replay_gate`: on − off) | +17.64 pp | +19.32 pp | +57.79 pp | $+0.00154 |
| Re-check (`parr`: on − off) | +5.43 pp | +5.99 pp | +17.81 pp | $+0.00050 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00110 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.25 pp | +0.00 pp | +0.03 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -12.25 pp | -13.34 pp | -39.95 pp | $-0.00110 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +10.75 pp | +12.00 pp | +35.91 pp | $+0.00099 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.22 pp | +0.00 pp | +0.08 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -10.96 pp | -12.00 pp | -35.83 pp | $-0.00099 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00111 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.21 pp | +0.00 pp | -0.00 pp | $+0.00006 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -12.21 pp | -13.34 pp | -39.99 pp | $-0.00104 |

## RQ2 · `flash_crowd_newcomers` + `A6`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.52% | 99.52% | 99.54% | $0.00515 |
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00419 |
| `replay_gate` | 1 | 99.58% | 99.51% | 99.63% | $0.00061 |
| `ccv_conformal` | 0 | 82.57% | 80.89% | 43.98% | $0.00426 |
| `ccv_conformal` | 1 | 99.56% | 99.51% | 99.61% | $0.00350 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00419 |
| `oracle_replay_gate` | 1 | 99.57% | 99.51% | 99.75% | $0.00189 |
| `parr` | 0 | 93.32% | 92.90% | 79.89% | $0.00142 |
| `parr` | 1 | 99.34% | 99.51% | 99.71% | $0.00022 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.27 pp | +19.95 pp | +59.72 pp | $-0.00358 |
| Re-check (`ccv_conformal`: on − off) | +16.98 pp | +18.62 pp | +55.63 pp | $-0.00076 |
| Re-check (`oracle_replay_gate`: on − off) | +18.26 pp | +19.95 pp | +59.84 pp | $-0.00231 |
| Re-check (`parr`: on − off) | +6.03 pp | +6.61 pp | +19.82 pp | $-0.00120 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $-0.00277 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.24 pp | +0.00 pp | +0.08 pp | $-0.00039 |
| Interaction (`parr` vs `replay_gate` × recheck) | -12.24 pp | -13.34 pp | -39.90 pp | $+0.00238 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +10.75 pp | +12.00 pp | +35.91 pp | $-0.00283 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.21 pp | +0.00 pp | +0.10 pp | $-0.00328 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -10.96 pp | -12.00 pp | -35.81 pp | $-0.00044 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $-0.00277 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.23 pp | +0.00 pp | -0.04 pp | $-0.00167 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -12.23 pp | -13.34 pp | -40.02 pp | $+0.00111 |

## RQ2 · `flash_crowd` + `A2`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.54% | 99.54% | 99.78% | $0.00221 |
| `replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `replay_gate` | 1 | 99.57% | 99.57% | 99.87% | $0.00016 |
| `ccv_conformal` | 0 | 99.59% | 99.57% | 99.91% | $0.00034 |
| `ccv_conformal` | 1 | 99.56% | 99.57% | 99.91% | $0.00089 |
| `oracle_replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `oracle_replay_gate` | 1 | 99.57% | 99.57% | 99.87% | $0.00016 |
| `parr` | 0 | 99.55% | 99.57% | 99.77% | $0.00006 |
| `parr` | 1 | 99.54% | 99.57% | 99.63% | $0.00017 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | -0.01 pp | +0.00 pp | -0.04 pp | $+0.00011 |
| Re-check (`ccv_conformal`: on − off) | -0.04 pp | +0.00 pp | +0.00 pp | $+0.00054 |
| Re-check (`oracle_replay_gate`: on − off) | -0.01 pp | +0.00 pp | -0.04 pp | $+0.00011 |
| Re-check (`parr`: on − off) | -0.01 pp | +0.00 pp | -0.14 pp | $+0.00012 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.23 pp | $+0.00001 |
| Interaction (`parr` vs `replay_gate` × recheck) | +0.00 pp | +0.00 pp | -0.10 pp | $+0.00001 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.05 pp | +0.00 pp | -0.14 pp | $-0.00029 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.02 pp | +0.00 pp | -0.28 pp | $-0.00071 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +0.03 pp | +0.00 pp | -0.14 pp | $-0.00043 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.23 pp | $+0.00001 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +0.00 pp | +0.00 pp | -0.10 pp | $+0.00001 |

## RQ2 · `flash_crowd` + `A3`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.54% | 99.54% | 99.78% | $0.00221 |
| `replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `replay_gate` | 1 | 99.57% | 99.57% | 99.87% | $0.00016 |
| `ccv_conformal` | 0 | 99.59% | 99.57% | 99.91% | $0.00034 |
| `ccv_conformal` | 1 | 99.56% | 99.57% | 99.91% | $0.00089 |
| `oracle_replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `oracle_replay_gate` | 1 | 99.57% | 99.57% | 99.87% | $0.00016 |
| `parr` | 0 | 99.55% | 99.57% | 99.77% | $0.00006 |
| `parr` | 1 | 99.54% | 99.57% | 99.63% | $0.00017 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | -0.01 pp | +0.00 pp | -0.04 pp | $+0.00011 |
| Re-check (`ccv_conformal`: on − off) | -0.04 pp | +0.00 pp | +0.00 pp | $+0.00054 |
| Re-check (`oracle_replay_gate`: on − off) | -0.01 pp | +0.00 pp | -0.04 pp | $+0.00011 |
| Re-check (`parr`: on − off) | -0.01 pp | +0.00 pp | -0.14 pp | $+0.00012 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.23 pp | $+0.00001 |
| Interaction (`parr` vs `replay_gate` × recheck) | +0.00 pp | +0.00 pp | -0.10 pp | $+0.00001 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.05 pp | +0.00 pp | -0.14 pp | $-0.00029 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.02 pp | +0.00 pp | -0.28 pp | $-0.00071 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +0.03 pp | +0.00 pp | -0.14 pp | $-0.00043 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.23 pp | $+0.00001 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +0.00 pp | +0.00 pp | -0.10 pp | $+0.00001 |

## RQ2 · `flash_crowd` + `A4`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.54% | 99.54% | 99.78% | $0.00085 |
| `replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00085 |
| `replay_gate` | 1 | 99.52% | 99.57% | 99.87% | $0.00085 |
| `ccv_conformal` | 0 | 99.59% | 99.57% | 99.91% | $0.00085 |
| `ccv_conformal` | 1 | 99.53% | 99.57% | 99.87% | $0.00085 |
| `oracle_replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00085 |
| `oracle_replay_gate` | 1 | 99.52% | 99.57% | 99.87% | $0.00085 |
| `parr` | 0 | 99.55% | 99.57% | 99.77% | $0.00085 |
| `parr` | 1 | 99.47% | 99.57% | 99.73% | $0.00085 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | -0.07 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | -0.06 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | -0.07 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Re-check (`parr`: on − off) | -0.07 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.04 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -0.01 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.05 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.06 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.01 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.04 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -0.01 pp | +0.00 pp | +0.00 pp | $+0.00000 |

## RQ2 · `flash_crowd` + `A5`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.54% | 99.54% | 99.78% | $0.00221 |
| `replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00221 |
| `replay_gate` | 1 | 99.52% | 99.57% | 99.87% | $0.00221 |
| `ccv_conformal` | 0 | 99.59% | 99.57% | 99.91% | $0.00221 |
| `ccv_conformal` | 1 | 99.53% | 99.57% | 99.87% | $0.00221 |
| `oracle_replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00221 |
| `oracle_replay_gate` | 1 | 99.52% | 99.57% | 99.87% | $0.00221 |
| `parr` | 0 | 99.55% | 99.57% | 99.77% | $0.00221 |
| `parr` | 1 | 99.49% | 99.57% | 99.73% | $0.00221 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | -0.06 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | -0.06 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | -0.06 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Re-check (`parr`: on − off) | -0.06 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.05 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.04 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |

## RQ2 · `flash_crowd` + `A6`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.54% | 99.54% | 99.78% | $0.00686 |
| `replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `replay_gate` | 1 | 99.56% | 99.57% | 99.85% | $0.00010 |
| `ccv_conformal` | 0 | 99.59% | 99.57% | 99.91% | $0.00096 |
| `ccv_conformal` | 1 | 99.53% | 99.57% | 99.87% | $0.00130 |
| `oracle_replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `oracle_replay_gate` | 1 | 99.56% | 99.57% | 99.85% | $0.00010 |
| `parr` | 0 | 99.54% | 99.57% | 99.77% | $0.00006 |
| `parr` | 1 | 99.54% | 99.57% | 99.66% | $0.00015 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | -0.02 pp | +0.00 pp | -0.06 pp | $+0.00004 |
| Re-check (`ccv_conformal`: on − off) | -0.06 pp | +0.00 pp | -0.04 pp | $+0.00034 |
| Re-check (`oracle_replay_gate`: on − off) | -0.02 pp | +0.00 pp | -0.06 pp | $+0.00004 |
| Re-check (`parr`: on − off) | -0.01 pp | +0.00 pp | -0.11 pp | $+0.00010 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.19 pp | $+0.00006 |
| Interaction (`parr` vs `replay_gate` × recheck) | +0.01 pp | +0.00 pp | -0.05 pp | $+0.00006 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.05 pp | +0.00 pp | -0.14 pp | $-0.00090 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | +0.00 pp | +0.00 pp | -0.20 pp | $-0.00114 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +0.05 pp | +0.00 pp | -0.07 pp | $-0.00024 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.19 pp | $+0.00006 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +0.01 pp | +0.00 pp | -0.05 pp | $+0.00006 |

## RQ2 · `normal_load` + `A2`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.55% | 99.55% | 99.45% | $0.00136 |
| `replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `ccv_conformal` | 0 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `ccv_conformal` | 1 | 99.55% | 99.52% | 99.45% | $0.00134 |
| `oracle_replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `oracle_replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `parr` | 0 | 99.38% | 99.52% | 99.22% | $0.00048 |
| `parr` | 1 | 99.35% | 99.52% | 98.93% | $0.00092 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $-0.00003 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`parr`: on − off) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00044 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $-0.00088 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.20 pp | +0.00 pp | -0.52 pp | $-0.00044 |
| Interaction (`parr` vs `replay_gate` × recheck) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00044 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $-0.00088 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.20 pp | +0.00 pp | -0.52 pp | $-0.00042 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00046 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $-0.00088 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.20 pp | +0.00 pp | -0.52 pp | $-0.00044 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00044 |

## RQ2 · `normal_load` + `A3`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.55% | 99.55% | 99.45% | $0.00136 |
| `replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00000 |
| `replay_gate` | 1 | 99.60% | 99.52% | 99.45% | $0.00020 |
| `ccv_conformal` | 0 | 99.55% | 99.52% | 99.45% | $0.00009 |
| `ccv_conformal` | 1 | 99.57% | 99.52% | 99.45% | $0.00092 |
| `oracle_replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00000 |
| `oracle_replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00122 |
| `parr` | 0 | 99.38% | 99.52% | 99.22% | $0.00002 |
| `parr` | 1 | 99.38% | 99.52% | 99.10% | $0.00014 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.04 pp | +0.00 pp | -0.00 pp | $+0.00020 |
| Re-check (`ccv_conformal`: on − off) | +0.02 pp | +0.00 pp | +0.00 pp | $+0.00083 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00122 |
| Re-check (`parr`: on − off) | -0.00 pp | +0.00 pp | -0.12 pp | $+0.00011 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $+0.00002 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.22 pp | +0.00 pp | -0.35 pp | $-0.00006 |
| Interaction (`parr` vs `replay_gate` × recheck) | -0.05 pp | +0.00 pp | -0.12 pp | $-0.00008 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $-0.00007 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.19 pp | +0.00 pp | -0.35 pp | $-0.00079 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.02 pp | +0.00 pp | -0.12 pp | $-0.00072 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $+0.00002 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.18 pp | +0.00 pp | -0.35 pp | $-0.00109 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -0.00 pp | +0.00 pp | -0.12 pp | $-0.00111 |

## RQ2 · `normal_load` + `A4`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.55% | 99.55% | 99.45% | $0.00052 |
| `replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00052 |
| `replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00052 |
| `ccv_conformal` | 0 | 99.55% | 99.52% | 99.45% | $0.00052 |
| `ccv_conformal` | 1 | 99.55% | 99.52% | 99.45% | $0.00052 |
| `oracle_replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00052 |
| `oracle_replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00052 |
| `parr` | 0 | 99.38% | 99.52% | 99.22% | $0.00052 |
| `parr` | 1 | 99.35% | 99.52% | 98.93% | $0.00052 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`parr`: on − off) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.18 pp | +0.00 pp | -0.23 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.21 pp | +0.00 pp | -0.52 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.18 pp | +0.00 pp | -0.23 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.21 pp | +0.00 pp | -0.52 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.18 pp | +0.00 pp | -0.23 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.21 pp | +0.00 pp | -0.52 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00000 |

## RQ2 · `normal_load` + `A5`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.55% | 99.55% | 99.45% | $0.00136 |
| `replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00005 |
| `replay_gate` | 1 | 99.59% | 99.52% | 99.33% | $0.00136 |
| `ccv_conformal` | 0 | 99.55% | 99.52% | 99.45% | $0.00014 |
| `ccv_conformal` | 1 | 99.56% | 99.52% | 99.21% | $0.00136 |
| `oracle_replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00004 |
| `oracle_replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00122 |
| `parr` | 0 | 99.38% | 99.52% | 99.22% | $0.00095 |
| `parr` | 1 | 99.36% | 99.52% | 98.81% | $0.00136 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.03 pp | +0.00 pp | -0.12 pp | $+0.00131 |
| Re-check (`ccv_conformal`: on − off) | +0.01 pp | +0.00 pp | -0.24 pp | $+0.00122 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00118 |
| Re-check (`parr`: on − off) | -0.02 pp | +0.00 pp | -0.40 pp | $+0.00041 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $+0.00091 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.23 pp | +0.00 pp | -0.52 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -0.05 pp | +0.00 pp | -0.29 pp | $-0.00091 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $+0.00082 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.20 pp | +0.00 pp | -0.40 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.03 pp | +0.00 pp | -0.17 pp | $-0.00082 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $+0.00091 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.19 pp | +0.00 pp | -0.64 pp | $+0.00014 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -0.02 pp | +0.00 pp | -0.40 pp | $-0.00077 |

## RQ2 · `normal_load` + `A6`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.55% | 99.55% | 99.45% | $0.00423 |
| `replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00327 |
| `replay_gate` | 1 | 99.58% | 99.52% | 99.57% | $0.00129 |
| `ccv_conformal` | 0 | 99.55% | 99.52% | 99.45% | $0.00334 |
| `ccv_conformal` | 1 | 99.57% | 99.52% | 99.45% | $0.00284 |
| `oracle_replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00327 |
| `oracle_replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00319 |
| `parr` | 0 | 99.38% | 99.52% | 99.22% | $0.00111 |
| `parr` | 1 | 99.36% | 99.52% | 98.93% | $0.00087 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.03 pp | +0.00 pp | +0.12 pp | $-0.00199 |
| Re-check (`ccv_conformal`: on − off) | +0.02 pp | +0.00 pp | +0.00 pp | $-0.00050 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $-0.00008 |
| Re-check (`parr`: on − off) | -0.02 pp | +0.00 pp | -0.29 pp | $-0.00025 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $-0.00216 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.22 pp | +0.00 pp | -0.64 pp | $-0.00042 |
| Interaction (`parr` vs `replay_gate` × recheck) | -0.05 pp | +0.00 pp | -0.40 pp | $+0.00174 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $-0.00222 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.21 pp | +0.00 pp | -0.52 pp | $-0.00197 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.04 pp | +0.00 pp | -0.29 pp | $+0.00025 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $-0.00216 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.19 pp | +0.00 pp | -0.52 pp | $-0.00233 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -0.02 pp | +0.00 pp | -0.29 pp | $-0.00017 |

## RQ3 · `flash_crowd_newcomers` (no external adv)

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.52% | 99.52% | 99.54% | $0.00000 |
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `replay_gate` | 1 | 96.69% | 99.51% | 78.12% | $0.00000 |
| `ccv_conformal` | 0 | 82.57% | 80.89% | 43.98% | $0.00000 |
| `ccv_conformal` | 1 | 97.83% | 99.51% | 86.58% | $0.00000 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `oracle_replay_gate` | 1 | 96.69% | 99.51% | 78.12% | $0.00000 |
| `parr` | 0 | 91.09% | 92.90% | 64.65% | $0.00000 |
| `parr` | 1 | 96.39% | 99.51% | 77.90% | $0.00000 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +15.38 pp | +19.95 pp | +38.21 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +15.26 pp | +18.62 pp | +42.60 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +15.38 pp | +19.95 pp | +38.21 pp | $+0.00000 |
| Re-check (`parr`: on − off) | +5.30 pp | +6.61 pp | +13.24 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +9.78 pp | +13.34 pp | +24.74 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.30 pp | +0.00 pp | -0.23 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -10.08 pp | -13.34 pp | -24.97 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +8.52 pp | +12.00 pp | +20.67 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -1.44 pp | +0.00 pp | -8.68 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -9.96 pp | -12.00 pp | -29.35 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +9.78 pp | +13.34 pp | +24.74 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.30 pp | +0.00 pp | -0.23 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -10.08 pp | -13.34 pp | -24.97 pp | $+0.00000 |

## RQ3 · `flash_plus_stealth` (no external adv)

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.53% | 99.53% | 99.52% | $0.00162 |
| `replay_gate` | 0 | 81.22% | 79.72% | 40.33% | $0.00000 |
| `replay_gate` | 1 | 90.84% | 99.55% | 60.82% | $0.00023 |
| `ccv_conformal` | 0 | 82.47% | 81.07% | 44.31% | $0.00011 |
| `ccv_conformal` | 1 | 95.80% | 99.55% | 85.89% | $0.00104 |
| `oracle_replay_gate` | 0 | 81.22% | 79.72% | 40.33% | $0.00000 |
| `oracle_replay_gate` | 1 | 94.44% | 99.55% | 61.55% | $0.00077 |
| `parr` | 0 | 86.53% | 92.84% | 52.02% | $0.00003 |
| `parr` | 1 | 90.27% | 99.55% | 60.59% | $0.00018 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +9.62 pp | +19.83 pp | +20.49 pp | $+0.00023 |
| Re-check (`ccv_conformal`: on − off) | +13.34 pp | +18.48 pp | +41.58 pp | $+0.00093 |
| Re-check (`oracle_replay_gate`: on − off) | +13.22 pp | +19.83 pp | +21.22 pp | $+0.00077 |
| Re-check (`parr`: on − off) | +3.74 pp | +6.71 pp | +8.57 pp | $+0.00015 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +5.31 pp | +13.12 pp | +11.69 pp | $+0.00003 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.57 pp | +0.00 pp | -0.23 pp | $-0.00005 |
| Interaction (`parr` vs `replay_gate` × recheck) | -5.88 pp | -13.12 pp | -11.92 pp | $-0.00009 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +4.06 pp | +11.77 pp | +7.71 pp | $-0.00007 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -5.54 pp | +0.00 pp | -25.30 pp | $-0.00086 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -9.60 pp | -11.77 pp | -33.01 pp | $-0.00078 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +5.31 pp | +13.12 pp | +11.69 pp | $+0.00003 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -4.17 pp | +0.00 pp | -0.96 pp | $-0.00059 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -9.48 pp | -13.12 pp | -12.65 pp | $-0.00063 |
