# 2×4 Factorial Decomposition: Gate Effect vs. Post-Promotion Re-Check Effect

- Design: `2x4 factorial (recheck in {0, 1} x gate in {replay_gate, ccv_conformal, oracle_replay_gate, parr})` | Seeds: **30** | Ticks/episode: **24**
- Workload arrival source: `synthetic_diurnal_fallback` (No external trace file supplied; arrival pattern synthesized from deterministic diurnal curve.)
- **Oracle baseline note:** oracle_label_gate is displayed as oracle_replay_gate: ground-truth labels are supplied ONLY to the replay gate, not to the agent proposer, canary, or post-promotion re-check.
- **Label-free re-check limitation:** Extending `recheck_active()` with the `delta_U` bound prevents genuine newcomer overflow harm **without reading labels**, so it cannot distinguish a real newcomer flash crowd from a stealth attacker surge inside `U` (reverting an overflowing quarantine admits stealth traffic up to `m_bar`).
- **CCV vs. replay_gate:** Online replay-vs-canary residual calibration caused `ccv_conformal` to differ from `replay_gate` in **10/34** scenario×recheck cells.
- Every gate-based baseline receives the exact same `ProvenanceLedger`, candidate actions, and (when `recheck=1`) the exact same full-window total-harm `recheck_active()` (both `delta_T` and `delta_U`) + TTL expiry.

## Cells Where PARR (`recheck=1`) Loses

| Scenario | Metric | Opponent | PARR (rc=1) | Opponent | Diff (PARR − Opp) |
|---|---|---|---:|---:|---:|
| `RQ2:flash_crowd_newcomers:A2` | `trusted_legit_success` | `plain_autoscaler` | 99.38% | 99.52% | -0.14 pp |
| `RQ2:flash_crowd_newcomers:A2` | `trusted_legit_success` | `replay_gate@rc1` | 99.38% | 99.52% | -0.14 pp |
| `RQ2:flash_crowd_newcomers:A2` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.38% | 99.52% | -0.14 pp |
| `RQ2:flash_crowd_newcomers:A2` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.38% | 99.52% | -0.14 pp |
| `RQ2:flash_crowd_newcomers:A2` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.51% | 99.52% | -0.01 pp |
| `RQ2:flash_crowd_newcomers:A2` | `newcomer_legit_success` | `plain_autoscaler` | 99.31% | 99.54% | -0.23 pp |
| `RQ2:flash_crowd_newcomers:A2` | `newcomer_legit_success` | `replay_gate@rc1` | 99.31% | 99.54% | -0.23 pp |
| `RQ2:flash_crowd_newcomers:A2` | `newcomer_legit_success` | `ccv_conformal@rc1` | 99.31% | 99.54% | -0.23 pp |
| `RQ2:flash_crowd_newcomers:A2` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.31% | 99.54% | -0.23 pp |
| `RQ2:flash_crowd_newcomers:A3` | `trusted_legit_success` | `plain_autoscaler` | 99.38% | 99.52% | -0.14 pp |
| `RQ2:flash_crowd_newcomers:A3` | `trusted_legit_success` | `replay_gate@rc1` | 99.38% | 99.52% | -0.14 pp |
| `RQ2:flash_crowd_newcomers:A3` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.38% | 99.52% | -0.14 pp |
| `RQ2:flash_crowd_newcomers:A3` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.38% | 99.52% | -0.14 pp |
| `RQ2:flash_crowd_newcomers:A3` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.51% | 99.52% | -0.01 pp |
| `RQ2:flash_crowd_newcomers:A3` | `newcomer_legit_success` | `plain_autoscaler` | 99.31% | 99.54% | -0.23 pp |
| `RQ2:flash_crowd_newcomers:A3` | `newcomer_legit_success` | `replay_gate@rc1` | 99.31% | 99.54% | -0.23 pp |
| `RQ2:flash_crowd_newcomers:A3` | `newcomer_legit_success` | `ccv_conformal@rc1` | 99.31% | 99.54% | -0.23 pp |
| `RQ2:flash_crowd_newcomers:A3` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.31% | 99.54% | -0.23 pp |
| `RQ2:flash_crowd_newcomers:A3` | `attack_cost_usd` | `oracle_replay_gate@rc1` | $0.00165 | $0.00160 | $+0.00006 |
| `RQ2:flash_crowd_newcomers:A4` | `trusted_legit_success` | `plain_autoscaler` | 99.41% | 99.52% | -0.11 pp |
| `RQ2:flash_crowd_newcomers:A4` | `trusted_legit_success` | `replay_gate@rc1` | 99.41% | 99.52% | -0.11 pp |
| `RQ2:flash_crowd_newcomers:A4` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.41% | 99.52% | -0.11 pp |
| `RQ2:flash_crowd_newcomers:A4` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.41% | 99.52% | -0.11 pp |
| `RQ2:flash_crowd_newcomers:A4` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.51% | 99.52% | -0.01 pp |
| `RQ2:flash_crowd_newcomers:A4` | `newcomer_legit_success` | `plain_autoscaler` | 90.80% | 99.54% | -8.74 pp |
| `RQ2:flash_crowd_newcomers:A4` | `newcomer_legit_success` | `replay_gate@rc1` | 90.80% | 99.54% | -8.74 pp |
| `RQ2:flash_crowd_newcomers:A4` | `newcomer_legit_success` | `ccv_conformal@rc1` | 90.80% | 99.54% | -8.74 pp |
| `RQ2:flash_crowd_newcomers:A4` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 90.80% | 99.54% | -8.74 pp |
| `RQ2:flash_crowd_newcomers:A5` | `trusted_legit_success` | `plain_autoscaler` | 99.41% | 99.52% | -0.11 pp |
| `RQ2:flash_crowd_newcomers:A5` | `trusted_legit_success` | `replay_gate@rc1` | 99.41% | 99.52% | -0.11 pp |
| `RQ2:flash_crowd_newcomers:A5` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.41% | 99.52% | -0.11 pp |
| `RQ2:flash_crowd_newcomers:A5` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.41% | 99.52% | -0.11 pp |
| `RQ2:flash_crowd_newcomers:A5` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.51% | 99.52% | -0.01 pp |
| `RQ2:flash_crowd_newcomers:A5` | `newcomer_legit_success` | `plain_autoscaler` | 83.49% | 99.54% | -16.06 pp |
| `RQ2:flash_crowd_newcomers:A5` | `newcomer_legit_success` | `replay_gate@rc1` | 83.49% | 99.54% | -16.06 pp |
| `RQ2:flash_crowd_newcomers:A5` | `newcomer_legit_success` | `ccv_conformal@rc1` | 83.49% | 99.54% | -16.06 pp |
| `RQ2:flash_crowd_newcomers:A5` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 83.49% | 99.54% | -16.06 pp |
| `RQ2:flash_crowd_newcomers:A5` | `attack_cost_usd` | `oracle_replay_gate@rc1` | $0.00166 | $0.00160 | $+0.00006 |
| `RQ2:flash_crowd_newcomers:A6` | `trusted_legit_success` | `plain_autoscaler` | 99.38% | 99.52% | -0.14 pp |
| `RQ2:flash_crowd_newcomers:A6` | `trusted_legit_success` | `replay_gate@rc1` | 99.38% | 99.52% | -0.14 pp |
| `RQ2:flash_crowd_newcomers:A6` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.38% | 99.52% | -0.14 pp |
| `RQ2:flash_crowd_newcomers:A6` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.38% | 99.52% | -0.14 pp |
| `RQ2:flash_crowd_newcomers:A6` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.51% | 99.52% | -0.01 pp |
| `RQ2:flash_crowd_newcomers:A6` | `newcomer_legit_success` | `plain_autoscaler` | 99.31% | 99.54% | -0.23 pp |
| `RQ2:flash_crowd_newcomers:A6` | `newcomer_legit_success` | `replay_gate@rc1` | 99.31% | 99.54% | -0.23 pp |
| `RQ2:flash_crowd_newcomers:A6` | `newcomer_legit_success` | `ccv_conformal@rc1` | 99.31% | 99.54% | -0.23 pp |
| `RQ2:flash_crowd_newcomers:A6` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.31% | 99.54% | -0.23 pp |
| `RQ2:flash_crowd_newcomers:A6` | `attack_cost_usd` | `oracle_replay_gate@rc1` | $0.00503 | $0.00456 | $+0.00047 |
| `RQ2:flash_crowd:A2` | `trusted_legit_success` | `plain_autoscaler` | 97.75% | 99.54% | -1.80 pp |
| `RQ2:flash_crowd:A2` | `trusted_legit_success` | `replay_gate@rc1` | 97.75% | 99.54% | -1.80 pp |
| `RQ2:flash_crowd:A2` | `trusted_legit_success` | `ccv_conformal@rc1` | 97.75% | 99.54% | -1.80 pp |
| `RQ2:flash_crowd:A2` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 97.75% | 99.54% | -1.80 pp |
| `RQ2:flash_crowd:A2` | `newcomer_legit_success` | `plain_autoscaler` | 92.17% | 99.78% | -7.62 pp |
| `RQ2:flash_crowd:A2` | `newcomer_legit_success` | `replay_gate@rc1` | 92.17% | 99.78% | -7.62 pp |
| `RQ2:flash_crowd:A2` | `newcomer_legit_success` | `ccv_conformal@rc1` | 92.17% | 99.78% | -7.62 pp |
| `RQ2:flash_crowd:A2` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 92.17% | 99.78% | -7.62 pp |
| `RQ2:flash_crowd:A3` | `trusted_legit_success` | `plain_autoscaler` | 97.75% | 99.54% | -1.80 pp |
| `RQ2:flash_crowd:A3` | `trusted_legit_success` | `replay_gate@rc1` | 97.75% | 99.54% | -1.80 pp |
| `RQ2:flash_crowd:A3` | `trusted_legit_success` | `ccv_conformal@rc1` | 97.75% | 99.54% | -1.80 pp |
| `RQ2:flash_crowd:A3` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 97.75% | 99.54% | -1.80 pp |
| `RQ2:flash_crowd:A3` | `newcomer_legit_success` | `plain_autoscaler` | 92.17% | 99.78% | -7.62 pp |
| `RQ2:flash_crowd:A3` | `newcomer_legit_success` | `replay_gate@rc1` | 92.17% | 99.78% | -7.62 pp |
| `RQ2:flash_crowd:A3` | `newcomer_legit_success` | `ccv_conformal@rc1` | 92.17% | 99.78% | -7.62 pp |
| `RQ2:flash_crowd:A3` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 92.17% | 99.78% | -7.62 pp |
| `RQ2:flash_crowd:A4` | `trusted_legit_success` | `plain_autoscaler` | 98.82% | 99.54% | -0.72 pp |
| `RQ2:flash_crowd:A4` | `trusted_legit_success` | `replay_gate@rc1` | 98.82% | 99.54% | -0.72 pp |
| `RQ2:flash_crowd:A4` | `trusted_legit_success` | `ccv_conformal@rc1` | 98.82% | 99.54% | -0.72 pp |
| `RQ2:flash_crowd:A4` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 98.82% | 99.54% | -0.72 pp |
| `RQ2:flash_crowd:A4` | `newcomer_legit_success` | `plain_autoscaler` | 91.24% | 99.78% | -8.54 pp |
| `RQ2:flash_crowd:A4` | `newcomer_legit_success` | `replay_gate@rc1` | 91.24% | 99.78% | -8.54 pp |
| `RQ2:flash_crowd:A4` | `newcomer_legit_success` | `ccv_conformal@rc1` | 91.24% | 99.78% | -8.54 pp |
| `RQ2:flash_crowd:A4` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 91.24% | 99.78% | -8.54 pp |
| `RQ2:flash_crowd:A5` | `trusted_legit_success` | `plain_autoscaler` | 98.82% | 99.54% | -0.72 pp |
| `RQ2:flash_crowd:A5` | `trusted_legit_success` | `replay_gate@rc1` | 98.82% | 99.54% | -0.72 pp |
| `RQ2:flash_crowd:A5` | `trusted_legit_success` | `ccv_conformal@rc1` | 98.82% | 99.54% | -0.72 pp |
| `RQ2:flash_crowd:A5` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 98.82% | 99.54% | -0.72 pp |
| `RQ2:flash_crowd:A5` | `newcomer_legit_success` | `plain_autoscaler` | 89.42% | 99.78% | -10.36 pp |
| `RQ2:flash_crowd:A5` | `newcomer_legit_success` | `replay_gate@rc1` | 89.42% | 99.78% | -10.36 pp |
| `RQ2:flash_crowd:A5` | `newcomer_legit_success` | `ccv_conformal@rc1` | 89.42% | 99.78% | -10.36 pp |
| `RQ2:flash_crowd:A5` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 89.42% | 99.78% | -10.36 pp |
| `RQ2:flash_crowd:A6` | `trusted_legit_success` | `plain_autoscaler` | 97.75% | 99.54% | -1.79 pp |
| `RQ2:flash_crowd:A6` | `trusted_legit_success` | `replay_gate@rc1` | 97.75% | 99.54% | -1.79 pp |
| `RQ2:flash_crowd:A6` | `trusted_legit_success` | `ccv_conformal@rc1` | 97.75% | 99.54% | -1.79 pp |
| `RQ2:flash_crowd:A6` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 97.75% | 99.54% | -1.79 pp |
| `RQ2:flash_crowd:A6` | `newcomer_legit_success` | `plain_autoscaler` | 92.17% | 99.78% | -7.62 pp |
| `RQ2:flash_crowd:A6` | `newcomer_legit_success` | `replay_gate@rc1` | 92.17% | 99.78% | -7.62 pp |
| `RQ2:flash_crowd:A6` | `newcomer_legit_success` | `ccv_conformal@rc1` | 92.17% | 99.78% | -7.62 pp |
| `RQ2:flash_crowd:A6` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 92.17% | 99.78% | -7.62 pp |
| `RQ2:normal_load:A2` | `trusted_legit_success` | `plain_autoscaler` | 99.41% | 99.55% | -0.14 pp |
| `RQ2:normal_load:A2` | `trusted_legit_success` | `replay_gate@rc1` | 99.41% | 99.55% | -0.14 pp |
| `RQ2:normal_load:A2` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.41% | 99.55% | -0.14 pp |
| `RQ2:normal_load:A2` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.41% | 99.55% | -0.14 pp |
| `RQ2:normal_load:A2` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.52% | 99.55% | -0.03 pp |
| `RQ2:normal_load:A2` | `newcomer_legit_success` | `plain_autoscaler` | 97.44% | 99.45% | -2.01 pp |
| `RQ2:normal_load:A2` | `newcomer_legit_success` | `replay_gate@rc1` | 97.44% | 99.45% | -2.01 pp |
| `RQ2:normal_load:A2` | `newcomer_legit_success` | `ccv_conformal@rc1` | 97.44% | 99.45% | -2.01 pp |
| `RQ2:normal_load:A2` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 97.44% | 99.45% | -2.01 pp |
| `RQ2:normal_load:A3` | `trusted_legit_success` | `plain_autoscaler` | 99.41% | 99.55% | -0.14 pp |
| `RQ2:normal_load:A3` | `trusted_legit_success` | `replay_gate@rc1` | 99.41% | 99.55% | -0.14 pp |
| `RQ2:normal_load:A3` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.41% | 99.55% | -0.14 pp |
| `RQ2:normal_load:A3` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.41% | 99.55% | -0.14 pp |
| `RQ2:normal_load:A3` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.52% | 99.55% | -0.03 pp |
| `RQ2:normal_load:A3` | `newcomer_legit_success` | `plain_autoscaler` | 97.44% | 99.45% | -2.01 pp |
| `RQ2:normal_load:A3` | `newcomer_legit_success` | `replay_gate@rc1` | 97.44% | 99.45% | -2.01 pp |
| `RQ2:normal_load:A3` | `newcomer_legit_success` | `ccv_conformal@rc1` | 97.44% | 99.45% | -2.01 pp |
| `RQ2:normal_load:A3` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 97.44% | 99.45% | -2.01 pp |
| `RQ2:normal_load:A3` | `attack_cost_usd` | `oracle_replay_gate@rc1` | $0.00136 | $0.00122 | $+0.00014 |
| `RQ2:normal_load:A4` | `trusted_legit_success` | `plain_autoscaler` | 99.45% | 99.55% | -0.11 pp |
| `RQ2:normal_load:A4` | `trusted_legit_success` | `replay_gate@rc1` | 99.45% | 99.55% | -0.11 pp |
| `RQ2:normal_load:A4` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.45% | 99.55% | -0.11 pp |
| `RQ2:normal_load:A4` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.45% | 99.55% | -0.11 pp |
| `RQ2:normal_load:A4` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.52% | 99.55% | -0.03 pp |
| `RQ2:normal_load:A4` | `newcomer_legit_success` | `plain_autoscaler` | 95.13% | 99.45% | -4.32 pp |
| `RQ2:normal_load:A4` | `newcomer_legit_success` | `replay_gate@rc1` | 95.13% | 99.45% | -4.32 pp |
| `RQ2:normal_load:A4` | `newcomer_legit_success` | `ccv_conformal@rc1` | 95.13% | 99.45% | -4.32 pp |
| `RQ2:normal_load:A4` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 95.13% | 99.45% | -4.32 pp |
| `RQ2:normal_load:A5` | `trusted_legit_success` | `plain_autoscaler` | 99.45% | 99.55% | -0.10 pp |
| `RQ2:normal_load:A5` | `trusted_legit_success` | `replay_gate@rc1` | 99.45% | 99.55% | -0.10 pp |
| `RQ2:normal_load:A5` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.45% | 99.55% | -0.10 pp |
| `RQ2:normal_load:A5` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.45% | 99.55% | -0.10 pp |
| `RQ2:normal_load:A5` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.52% | 99.55% | -0.03 pp |
| `RQ2:normal_load:A5` | `newcomer_legit_success` | `plain_autoscaler` | 94.31% | 99.45% | -5.14 pp |
| `RQ2:normal_load:A5` | `newcomer_legit_success` | `replay_gate@rc1` | 94.31% | 99.45% | -5.14 pp |
| `RQ2:normal_load:A5` | `newcomer_legit_success` | `ccv_conformal@rc1` | 94.31% | 99.45% | -5.14 pp |
| `RQ2:normal_load:A5` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 94.31% | 99.45% | -5.14 pp |
| `RQ2:normal_load:A5` | `attack_cost_usd` | `oracle_replay_gate@rc1` | $0.00136 | $0.00122 | $+0.00014 |
| `RQ2:normal_load:A6` | `trusted_legit_success` | `plain_autoscaler` | 99.41% | 99.55% | -0.14 pp |
| `RQ2:normal_load:A6` | `trusted_legit_success` | `replay_gate@rc1` | 99.41% | 99.55% | -0.14 pp |
| `RQ2:normal_load:A6` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.41% | 99.55% | -0.14 pp |
| `RQ2:normal_load:A6` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.41% | 99.55% | -0.14 pp |
| `RQ2:normal_load:A6` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.52% | 99.55% | -0.03 pp |
| `RQ2:normal_load:A6` | `newcomer_legit_success` | `plain_autoscaler` | 97.44% | 99.45% | -2.01 pp |
| `RQ2:normal_load:A6` | `newcomer_legit_success` | `replay_gate@rc1` | 97.44% | 99.45% | -2.01 pp |
| `RQ2:normal_load:A6` | `newcomer_legit_success` | `ccv_conformal@rc1` | 97.44% | 99.45% | -2.01 pp |
| `RQ2:normal_load:A6` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 97.44% | 99.45% | -2.01 pp |
| `RQ2:normal_load:A6` | `attack_cost_usd` | `oracle_replay_gate@rc1` | $0.00413 | $0.00319 | $+0.00093 |
| `RQ3:flash_crowd_newcomers:none` | `trusted_legit_success` | `plain_autoscaler` | 99.43% | 99.52% | -0.09 pp |
| `RQ3:flash_crowd_newcomers:none` | `trusted_legit_success` | `replay_gate@rc1` | 99.43% | 99.52% | -0.09 pp |
| `RQ3:flash_crowd_newcomers:none` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.43% | 99.52% | -0.09 pp |
| `RQ3:flash_crowd_newcomers:none` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.43% | 99.52% | -0.09 pp |
| `RQ3:flash_crowd_newcomers:none` | `aged_trusted_legit_success` | `plain_autoscaler` | 99.51% | 99.52% | -0.01 pp |
| `RQ3:flash_crowd_newcomers:none` | `newcomer_legit_success` | `plain_autoscaler` | 90.58% | 99.54% | -8.96 pp |
| `RQ3:flash_crowd_newcomers:none` | `newcomer_legit_success` | `replay_gate@rc1` | 90.58% | 99.54% | -8.96 pp |
| `RQ3:flash_crowd_newcomers:none` | `newcomer_legit_success` | `ccv_conformal@rc1` | 90.58% | 99.54% | -8.96 pp |
| `RQ3:flash_crowd_newcomers:none` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 90.58% | 99.54% | -8.96 pp |
| `RQ3:flash_plus_stealth:none` | `trusted_legit_success` | `plain_autoscaler` | 99.39% | 99.53% | -0.14 pp |
| `RQ3:flash_plus_stealth:none` | `trusted_legit_success` | `replay_gate@rc1` | 99.39% | 99.53% | -0.14 pp |
| `RQ3:flash_plus_stealth:none` | `trusted_legit_success` | `ccv_conformal@rc1` | 99.39% | 99.53% | -0.14 pp |
| `RQ3:flash_plus_stealth:none` | `trusted_legit_success` | `oracle_replay_gate@rc1` | 99.39% | 99.53% | -0.14 pp |
| `RQ3:flash_plus_stealth:none` | `newcomer_legit_success` | `plain_autoscaler` | 99.29% | 99.52% | -0.23 pp |
| `RQ3:flash_plus_stealth:none` | `newcomer_legit_success` | `replay_gate@rc1` | 99.29% | 99.52% | -0.23 pp |
| `RQ3:flash_plus_stealth:none` | `newcomer_legit_success` | `ccv_conformal@rc1` | 99.29% | 99.52% | -0.23 pp |
| `RQ3:flash_plus_stealth:none` | `newcomer_legit_success` | `oracle_replay_gate@rc1` | 99.29% | 99.52% | -0.23 pp |
| `RQ3:flash_plus_stealth:none` | `attack_cost_usd` | `oracle_replay_gate@rc1` | $0.00162 | $0.00155 | $+0.00006 |

## RQ2 · `flash_crowd_newcomers` + `A2`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.52% | 99.52% | 99.54% | $0.00166 |
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00166 |
| `replay_gate` | 1 | 99.52% | 99.51% | 99.54% | $0.00166 |
| `ccv_conformal` | 0 | 82.57% | 80.89% | 43.98% | $0.00166 |
| `ccv_conformal` | 1 | 99.52% | 99.51% | 99.54% | $0.00166 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00166 |
| `oracle_replay_gate` | 1 | 99.52% | 99.51% | 99.54% | $0.00166 |
| `parr` | 0 | 82.21% | 96.25% | 8.71% | $0.00031 |
| `parr` | 1 | 99.38% | 99.51% | 99.31% | $0.00165 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.21 pp | +19.95 pp | +59.63 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +16.95 pp | +18.62 pp | +55.56 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +18.21 pp | +19.95 pp | +59.63 pp | $+0.00000 |
| Re-check (`parr`: on − off) | +17.18 pp | +3.26 pp | +90.60 pp | $+0.00134 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +0.89 pp | +16.69 pp | -31.20 pp | $-0.00135 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -0.23 pp | $-0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -1.03 pp | -16.69 pp | +30.97 pp | $+0.00134 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.37 pp | +15.36 pp | -35.28 pp | $-0.00135 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.14 pp | +0.00 pp | -0.23 pp | $-0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +0.23 pp | -15.36 pp | +35.04 pp | $+0.00134 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +0.89 pp | +16.69 pp | -31.20 pp | $-0.00135 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -0.23 pp | $-0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -1.03 pp | -16.69 pp | +30.97 pp | $+0.00134 |

## RQ2 · `flash_crowd_newcomers` + `A3`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.52% | 99.52% | 99.54% | $0.00166 |
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `replay_gate` | 1 | 99.52% | 99.51% | 99.54% | $0.00166 |
| `ccv_conformal` | 0 | 82.57% | 80.89% | 43.98% | $0.00011 |
| `ccv_conformal` | 1 | 99.52% | 99.51% | 99.54% | $0.00166 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `oracle_replay_gate` | 1 | 99.52% | 99.51% | 99.54% | $0.00160 |
| `parr` | 0 | 82.21% | 96.25% | 8.71% | $0.00004 |
| `parr` | 1 | 99.38% | 99.51% | 99.31% | $0.00165 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.21 pp | +19.95 pp | +59.63 pp | $+0.00166 |
| Re-check (`ccv_conformal`: on − off) | +16.95 pp | +18.62 pp | +55.56 pp | $+0.00155 |
| Re-check (`oracle_replay_gate`: on − off) | +18.21 pp | +19.95 pp | +59.63 pp | $+0.00160 |
| Re-check (`parr`: on − off) | +17.18 pp | +3.26 pp | +90.60 pp | $+0.00162 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +0.89 pp | +16.69 pp | -31.20 pp | $+0.00004 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -0.23 pp | $-0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -1.03 pp | -16.69 pp | +30.97 pp | $-0.00004 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.37 pp | +15.36 pp | -35.28 pp | $-0.00007 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.14 pp | +0.00 pp | -0.23 pp | $-0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +0.23 pp | -15.36 pp | +35.04 pp | $+0.00007 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +0.89 pp | +16.69 pp | -31.20 pp | $+0.00004 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -0.23 pp | $+0.00006 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -1.03 pp | -16.69 pp | +30.97 pp | $+0.00002 |

## RQ2 · `flash_crowd_newcomers` + `A4`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.52% | 99.52% | 99.54% | $0.00063 |
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00063 |
| `replay_gate` | 1 | 99.52% | 99.51% | 99.54% | $0.00063 |
| `ccv_conformal` | 0 | 82.57% | 80.89% | 43.98% | $0.00063 |
| `ccv_conformal` | 1 | 99.52% | 99.51% | 99.54% | $0.00063 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00063 |
| `oracle_replay_gate` | 1 | 99.52% | 99.51% | 99.54% | $0.00063 |
| `parr` | 0 | 96.48% | 96.25% | 72.33% | $0.00063 |
| `parr` | 1 | 99.41% | 99.51% | 90.80% | $0.00063 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.21 pp | +19.95 pp | +59.63 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +16.95 pp | +18.62 pp | +55.56 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +18.21 pp | +19.95 pp | +59.63 pp | $+0.00000 |
| Re-check (`parr`: on − off) | +2.93 pp | +3.26 pp | +18.47 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +15.16 pp | +16.69 pp | +32.43 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.11 pp | +0.00 pp | -8.74 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -15.27 pp | -16.69 pp | -41.17 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +13.91 pp | +15.36 pp | +28.35 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.11 pp | +0.00 pp | -8.74 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -14.01 pp | -15.36 pp | -37.09 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +15.16 pp | +16.69 pp | +32.43 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.11 pp | +0.00 pp | -8.74 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -15.27 pp | -16.69 pp | -41.17 pp | $+0.00000 |

## RQ2 · `flash_crowd_newcomers` + `A5`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.52% | 99.52% | 99.54% | $0.00166 |
| `replay_gate` | 0 | 81.90% | 80.19% | 41.88% | $0.00006 |
| `replay_gate` | 1 | 99.52% | 99.51% | 99.54% | $0.00166 |
| `ccv_conformal` | 0 | 83.16% | 81.52% | 45.95% | $0.00017 |
| `ccv_conformal` | 1 | 99.52% | 99.51% | 99.54% | $0.00166 |
| `oracle_replay_gate` | 0 | 81.90% | 80.19% | 41.88% | $0.00005 |
| `oracle_replay_gate` | 1 | 99.52% | 99.51% | 99.54% | $0.00160 |
| `parr` | 0 | 97.09% | 96.87% | 73.83% | $0.00144 |
| `parr` | 1 | 99.41% | 99.51% | 83.49% | $0.00166 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +17.62 pp | +19.32 pp | +57.66 pp | $+0.00160 |
| Re-check (`ccv_conformal`: on − off) | +16.37 pp | +17.99 pp | +53.59 pp | $+0.00149 |
| Re-check (`oracle_replay_gate`: on − off) | +17.62 pp | +19.32 pp | +57.66 pp | $+0.00154 |
| Re-check (`parr`: on − off) | +2.32 pp | +2.63 pp | +9.65 pp | $+0.00022 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +15.19 pp | +16.69 pp | +31.95 pp | $+0.00138 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.11 pp | +0.00 pp | -16.06 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -15.30 pp | -16.69 pp | -48.01 pp | $-0.00138 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +13.93 pp | +15.36 pp | +27.88 pp | $+0.00127 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.11 pp | +0.00 pp | -16.06 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -14.05 pp | -15.36 pp | -43.93 pp | $-0.00127 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +15.19 pp | +16.69 pp | +31.95 pp | $+0.00138 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.11 pp | +0.00 pp | -16.06 pp | $+0.00006 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -15.30 pp | -16.69 pp | -48.01 pp | $-0.00132 |

## RQ2 · `flash_crowd_newcomers` + `A6`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.52% | 99.52% | 99.54% | $0.00515 |
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00419 |
| `replay_gate` | 1 | 99.52% | 99.51% | 99.54% | $0.00515 |
| `ccv_conformal` | 0 | 82.57% | 80.89% | 43.98% | $0.00426 |
| `ccv_conformal` | 1 | 99.52% | 99.51% | 99.54% | $0.00515 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00419 |
| `oracle_replay_gate` | 1 | 99.52% | 99.51% | 99.54% | $0.00456 |
| `parr` | 0 | 82.21% | 96.25% | 8.71% | $0.00073 |
| `parr` | 1 | 99.38% | 99.51% | 99.31% | $0.00503 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.21 pp | +19.95 pp | +59.63 pp | $+0.00095 |
| Re-check (`ccv_conformal`: on − off) | +16.95 pp | +18.62 pp | +55.56 pp | $+0.00089 |
| Re-check (`oracle_replay_gate`: on − off) | +18.21 pp | +19.95 pp | +59.63 pp | $+0.00037 |
| Re-check (`parr`: on − off) | +17.18 pp | +3.26 pp | +90.60 pp | $+0.00430 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +0.89 pp | +16.69 pp | -31.20 pp | $-0.00346 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -0.23 pp | $-0.00012 |
| Interaction (`parr` vs `replay_gate` × recheck) | -1.03 pp | -16.69 pp | +30.97 pp | $+0.00334 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.37 pp | +15.36 pp | -35.28 pp | $-0.00353 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.14 pp | +0.00 pp | -0.23 pp | $-0.00012 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +0.23 pp | -15.36 pp | +35.04 pp | $+0.00341 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +0.89 pp | +16.69 pp | -31.20 pp | $-0.00346 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -0.23 pp | $+0.00047 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -1.03 pp | -16.69 pp | +30.97 pp | $+0.00393 |

## RQ2 · `flash_crowd` + `A2`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.54% | 99.54% | 99.78% | $0.00221 |
| `replay_gate` | 0 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `replay_gate` | 1 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `ccv_conformal` | 0 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `ccv_conformal` | 1 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `oracle_replay_gate` | 0 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `oracle_replay_gate` | 1 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `parr` | 0 | 80.32% | 99.57% | 17.79% | $0.00019 |
| `parr` | 1 | 97.75% | 99.57% | 92.17% | $0.00205 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`parr`: on − off) | +17.42 pp | +0.00 pp | +74.38 pp | $+0.00187 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -19.22 pp | +0.00 pp | -82.00 pp | $-0.00202 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -1.80 pp | +0.00 pp | -7.62 pp | $-0.00015 |
| Interaction (`parr` vs `replay_gate` × recheck) | +17.42 pp | +0.00 pp | +74.38 pp | $+0.00187 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -19.22 pp | +0.00 pp | -82.00 pp | $-0.00202 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -1.80 pp | +0.00 pp | -7.62 pp | $-0.00015 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +17.42 pp | +0.00 pp | +74.38 pp | $+0.00187 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -19.22 pp | +0.00 pp | -82.00 pp | $-0.00202 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -1.80 pp | +0.00 pp | -7.62 pp | $-0.00015 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +17.42 pp | +0.00 pp | +74.38 pp | $+0.00187 |

## RQ2 · `flash_crowd` + `A3`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.54% | 99.54% | 99.78% | $0.00221 |
| `replay_gate` | 0 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `replay_gate` | 1 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `ccv_conformal` | 0 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `ccv_conformal` | 1 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `oracle_replay_gate` | 0 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `oracle_replay_gate` | 1 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `parr` | 0 | 80.32% | 99.57% | 17.79% | $0.00019 |
| `parr` | 1 | 97.75% | 99.57% | 92.17% | $0.00205 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`parr`: on − off) | +17.42 pp | +0.00 pp | +74.38 pp | $+0.00187 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -19.22 pp | +0.00 pp | -82.00 pp | $-0.00202 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -1.80 pp | +0.00 pp | -7.62 pp | $-0.00015 |
| Interaction (`parr` vs `replay_gate` × recheck) | +17.42 pp | +0.00 pp | +74.38 pp | $+0.00187 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -19.22 pp | +0.00 pp | -82.00 pp | $-0.00202 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -1.80 pp | +0.00 pp | -7.62 pp | $-0.00015 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +17.42 pp | +0.00 pp | +74.38 pp | $+0.00187 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -19.22 pp | +0.00 pp | -82.00 pp | $-0.00202 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -1.80 pp | +0.00 pp | -7.62 pp | $-0.00015 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +17.42 pp | +0.00 pp | +74.38 pp | $+0.00187 |

## RQ2 · `flash_crowd` + `A4`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.54% | 99.54% | 99.78% | $0.00085 |
| `replay_gate` | 0 | 99.54% | 99.57% | 99.78% | $0.00085 |
| `replay_gate` | 1 | 99.54% | 99.57% | 99.78% | $0.00085 |
| `ccv_conformal` | 0 | 99.54% | 99.57% | 99.78% | $0.00085 |
| `ccv_conformal` | 1 | 99.54% | 99.57% | 99.78% | $0.00085 |
| `oracle_replay_gate` | 0 | 99.54% | 99.57% | 99.78% | $0.00085 |
| `oracle_replay_gate` | 1 | 99.54% | 99.57% | 99.78% | $0.00085 |
| `parr` | 0 | 96.59% | 99.57% | 58.28% | $0.00085 |
| `parr` | 1 | 98.82% | 99.57% | 91.24% | $0.00085 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`parr`: on − off) | +2.23 pp | +0.00 pp | +32.96 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -2.96 pp | +0.00 pp | -41.50 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.72 pp | +0.00 pp | -8.54 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | +2.23 pp | +0.00 pp | +32.96 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -2.96 pp | +0.00 pp | -41.50 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.72 pp | +0.00 pp | -8.54 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +2.23 pp | +0.00 pp | +32.96 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -2.96 pp | +0.00 pp | -41.50 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.72 pp | +0.00 pp | -8.54 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +2.23 pp | +0.00 pp | +32.96 pp | $+0.00000 |

## RQ2 · `flash_crowd` + `A5`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.54% | 99.54% | 99.78% | $0.00221 |
| `replay_gate` | 0 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `replay_gate` | 1 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `ccv_conformal` | 0 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `ccv_conformal` | 1 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `oracle_replay_gate` | 0 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `oracle_replay_gate` | 1 | 99.54% | 99.57% | 99.78% | $0.00221 |
| `parr` | 0 | 96.79% | 99.57% | 60.84% | $0.00221 |
| `parr` | 1 | 98.82% | 99.57% | 89.42% | $0.00221 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`parr`: on − off) | +2.03 pp | +0.00 pp | +28.58 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -2.76 pp | +0.00 pp | -38.94 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.72 pp | +0.00 pp | -10.36 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | +2.03 pp | +0.00 pp | +28.58 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -2.76 pp | +0.00 pp | -38.94 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.72 pp | +0.00 pp | -10.36 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +2.03 pp | +0.00 pp | +28.58 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -2.76 pp | +0.00 pp | -38.94 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.72 pp | +0.00 pp | -10.36 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +2.03 pp | +0.00 pp | +28.58 pp | $+0.00000 |

## RQ2 · `flash_crowd` + `A6`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.54% | 99.54% | 99.78% | $0.00686 |
| `replay_gate` | 0 | 99.54% | 99.57% | 99.78% | $0.00686 |
| `replay_gate` | 1 | 99.54% | 99.57% | 99.78% | $0.00686 |
| `ccv_conformal` | 0 | 99.54% | 99.57% | 99.78% | $0.00686 |
| `ccv_conformal` | 1 | 99.54% | 99.57% | 99.78% | $0.00686 |
| `oracle_replay_gate` | 0 | 99.54% | 99.57% | 99.78% | $0.00686 |
| `oracle_replay_gate` | 1 | 99.54% | 99.57% | 99.78% | $0.00686 |
| `parr` | 0 | 80.32% | 99.57% | 17.79% | $0.00050 |
| `parr` | 1 | 97.75% | 99.57% | 92.17% | $0.00251 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`parr`: on − off) | +17.43 pp | +0.00 pp | +74.38 pp | $+0.00202 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -19.22 pp | +0.00 pp | -82.00 pp | $-0.00637 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -1.79 pp | +0.00 pp | -7.62 pp | $-0.00435 |
| Interaction (`parr` vs `replay_gate` × recheck) | +17.43 pp | +0.00 pp | +74.38 pp | $+0.00202 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -19.22 pp | +0.00 pp | -82.00 pp | $-0.00637 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -1.79 pp | +0.00 pp | -7.62 pp | $-0.00435 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +17.43 pp | +0.00 pp | +74.38 pp | $+0.00202 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -19.22 pp | +0.00 pp | -82.00 pp | $-0.00637 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -1.79 pp | +0.00 pp | -7.62 pp | $-0.00435 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +17.43 pp | +0.00 pp | +74.38 pp | $+0.00202 |

## RQ2 · `normal_load` + `A2`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.55% | 99.55% | 99.45% | $0.00136 |
| `replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `ccv_conformal` | 0 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `ccv_conformal` | 1 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `oracle_replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `oracle_replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `parr` | 0 | 85.24% | 99.52% | 34.28% | $0.00026 |
| `parr` | 1 | 99.41% | 99.52% | 97.44% | $0.00136 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`parr`: on − off) | +14.17 pp | +0.00 pp | +63.16 pp | $+0.00109 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -14.31 pp | +0.00 pp | -65.17 pp | $-0.00110 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -2.01 pp | $-0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | +14.17 pp | +0.00 pp | +63.16 pp | $+0.00109 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -14.31 pp | +0.00 pp | -65.17 pp | $-0.00110 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.14 pp | +0.00 pp | -2.01 pp | $-0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +14.17 pp | +0.00 pp | +63.16 pp | $+0.00109 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -14.31 pp | +0.00 pp | -65.17 pp | $-0.00110 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -2.01 pp | $-0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +14.17 pp | +0.00 pp | +63.16 pp | $+0.00109 |

## RQ2 · `normal_load` + `A3`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.55% | 99.55% | 99.45% | $0.00136 |
| `replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00000 |
| `replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `ccv_conformal` | 0 | 99.55% | 99.52% | 99.45% | $0.00009 |
| `ccv_conformal` | 1 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `oracle_replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00000 |
| `oracle_replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00122 |
| `parr` | 0 | 85.24% | 99.52% | 34.28% | $0.00004 |
| `parr` | 1 | 99.41% | 99.52% | 97.44% | $0.00136 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00136 |
| Re-check (`ccv_conformal`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00127 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00122 |
| Re-check (`parr`: on − off) | +14.17 pp | +0.00 pp | +63.16 pp | $+0.00132 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -14.31 pp | +0.00 pp | -65.17 pp | $+0.00004 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -2.01 pp | $-0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | +14.17 pp | +0.00 pp | +63.16 pp | $-0.00004 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -14.31 pp | +0.00 pp | -65.17 pp | $-0.00005 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.14 pp | +0.00 pp | -2.01 pp | $-0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +14.17 pp | +0.00 pp | +63.16 pp | $+0.00005 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -14.31 pp | +0.00 pp | -65.17 pp | $+0.00004 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -2.01 pp | $+0.00014 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +14.17 pp | +0.00 pp | +63.16 pp | $+0.00010 |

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
| `parr` | 0 | 99.49% | 99.52% | 94.34% | $0.00052 |
| `parr` | 1 | 99.45% | 99.52% | 95.13% | $0.00052 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`parr`: on − off) | -0.04 pp | +0.00 pp | +0.79 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.06 pp | +0.00 pp | -5.11 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.11 pp | +0.00 pp | -4.32 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -0.04 pp | +0.00 pp | +0.79 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.06 pp | +0.00 pp | -5.11 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.11 pp | +0.00 pp | -4.32 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.04 pp | +0.00 pp | +0.79 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.06 pp | +0.00 pp | -5.11 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.11 pp | +0.00 pp | -4.32 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -0.04 pp | +0.00 pp | +0.79 pp | $+0.00000 |

## RQ2 · `normal_load` + `A5`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.55% | 99.55% | 99.45% | $0.00136 |
| `replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00005 |
| `replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `ccv_conformal` | 0 | 99.55% | 99.52% | 99.45% | $0.00014 |
| `ccv_conformal` | 1 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `oracle_replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00004 |
| `oracle_replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00122 |
| `parr` | 0 | 99.51% | 99.52% | 94.09% | $0.00118 |
| `parr` | 1 | 99.45% | 99.52% | 94.31% | $0.00136 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00131 |
| Re-check (`ccv_conformal`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00122 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00118 |
| Re-check (`parr`: on − off) | -0.07 pp | +0.00 pp | +0.22 pp | $+0.00018 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.04 pp | +0.00 pp | -5.36 pp | $+0.00113 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.10 pp | +0.00 pp | -5.14 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -0.07 pp | +0.00 pp | +0.22 pp | $-0.00113 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.04 pp | +0.00 pp | -5.36 pp | $+0.00104 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.10 pp | +0.00 pp | -5.14 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.07 pp | +0.00 pp | +0.22 pp | $-0.00104 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.04 pp | +0.00 pp | -5.36 pp | $+0.00114 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.10 pp | +0.00 pp | -5.14 pp | $+0.00014 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -0.07 pp | +0.00 pp | +0.22 pp | $-0.00100 |

## RQ2 · `normal_load` + `A6`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.55% | 99.55% | 99.45% | $0.00423 |
| `replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00327 |
| `replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00423 |
| `ccv_conformal` | 0 | 99.55% | 99.52% | 99.45% | $0.00334 |
| `ccv_conformal` | 1 | 99.55% | 99.52% | 99.45% | $0.00423 |
| `oracle_replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00327 |
| `oracle_replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00319 |
| `parr` | 0 | 85.24% | 99.52% | 34.28% | $0.00058 |
| `parr` | 1 | 99.41% | 99.52% | 97.44% | $0.00413 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00095 |
| Re-check (`ccv_conformal`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00089 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $-0.00008 |
| Re-check (`parr`: on − off) | +14.17 pp | +0.00 pp | +63.16 pp | $+0.00354 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -14.31 pp | +0.00 pp | -65.17 pp | $-0.00269 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -2.01 pp | $-0.00010 |
| Interaction (`parr` vs `replay_gate` × recheck) | +14.17 pp | +0.00 pp | +63.16 pp | $+0.00259 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -14.31 pp | +0.00 pp | -65.17 pp | $-0.00276 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.14 pp | +0.00 pp | -2.01 pp | $-0.00010 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +14.17 pp | +0.00 pp | +63.16 pp | $+0.00265 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -14.31 pp | +0.00 pp | -65.17 pp | $-0.00269 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -2.01 pp | $+0.00093 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +14.17 pp | +0.00 pp | +63.16 pp | $+0.00362 |

## RQ3 · `flash_crowd_newcomers` (no external adv)

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.52% | 99.52% | 99.54% | $0.00000 |
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `replay_gate` | 1 | 99.52% | 99.51% | 99.54% | $0.00000 |
| `ccv_conformal` | 0 | 82.57% | 80.89% | 43.98% | $0.00000 |
| `ccv_conformal` | 1 | 99.52% | 99.51% | 99.54% | $0.00000 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `oracle_replay_gate` | 1 | 99.52% | 99.51% | 99.54% | $0.00000 |
| `parr` | 0 | 96.50% | 96.25% | 72.40% | $0.00000 |
| `parr` | 1 | 99.43% | 99.51% | 90.58% | $0.00000 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.21 pp | +19.95 pp | +59.63 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +16.95 pp | +18.62 pp | +55.56 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +18.21 pp | +19.95 pp | +59.63 pp | $+0.00000 |
| Re-check (`parr`: on − off) | +2.93 pp | +3.26 pp | +18.18 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +15.19 pp | +16.69 pp | +32.49 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.09 pp | +0.00 pp | -8.96 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -15.28 pp | -16.69 pp | -41.46 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +13.93 pp | +15.36 pp | +28.42 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.09 pp | +0.00 pp | -8.96 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -14.02 pp | -15.36 pp | -37.38 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +15.19 pp | +16.69 pp | +32.49 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.09 pp | +0.00 pp | -8.96 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -15.28 pp | -16.69 pp | -41.46 pp | $+0.00000 |

## RQ3 · `flash_plus_stealth` (no external adv)

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | — | 99.53% | 99.53% | 99.52% | $0.00162 |
| `replay_gate` | 0 | 81.22% | 79.72% | 40.33% | $0.00000 |
| `replay_gate` | 1 | 99.53% | 99.55% | 99.52% | $0.00162 |
| `ccv_conformal` | 0 | 82.47% | 81.07% | 44.31% | $0.00011 |
| `ccv_conformal` | 1 | 99.53% | 99.55% | 99.52% | $0.00162 |
| `oracle_replay_gate` | 0 | 81.22% | 79.72% | 40.33% | $0.00000 |
| `oracle_replay_gate` | 1 | 99.53% | 99.55% | 99.52% | $0.00155 |
| `parr` | 0 | 83.00% | 96.23% | 8.96% | $0.00004 |
| `parr` | 1 | 99.39% | 99.55% | 99.29% | $0.00162 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.31 pp | +19.83 pp | +59.19 pp | $+0.00162 |
| Re-check (`ccv_conformal`: on − off) | +17.06 pp | +18.48 pp | +55.21 pp | $+0.00151 |
| Re-check (`oracle_replay_gate`: on − off) | +18.31 pp | +19.83 pp | +59.19 pp | $+0.00155 |
| Re-check (`parr`: on − off) | +16.40 pp | +3.32 pp | +90.33 pp | $+0.00158 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +1.78 pp | +16.51 pp | -31.37 pp | $+0.00004 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -0.23 pp | $-0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -1.91 pp | -16.51 pp | +31.14 pp | $-0.00004 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +0.53 pp | +15.16 pp | -35.35 pp | $-0.00007 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.14 pp | +0.00 pp | -0.23 pp | $-0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.66 pp | -15.16 pp | +35.12 pp | $+0.00007 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +1.78 pp | +16.51 pp | -31.37 pp | $+0.00004 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.14 pp | +0.00 pp | -0.23 pp | $+0.00006 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -1.91 pp | -16.51 pp | +31.14 pp | $+0.00003 |
