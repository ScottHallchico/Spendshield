# SpendShield Experiment Results (Time-Stepped, Label-Free)

- Total simulated episodes: **240** (10 seeds × 6 scenarios × 4 baselines, 24 ticks/episode)
- DoW/Mixed cost reduction — `rules_only` vs `plain_autoscaler`: **79.42%**
- DoW/Mixed cost reduction — `full_pipeline` vs `plain_autoscaler`: **79.42%** (incremental vs `rules_only`: **0.0%**)
- Full Pipeline average legitimate request success (oracle metric, label-free decision path): **94.87%**
- Injected faulty intents blocked (N=40, 4 templates × 10 seeds): Full Pipeline **40/40** (100.0%) vs Gate-Only **30/40** (75.0%)
- Note: Synthetic noise-based calibration error figures have been removed; real-cloud validation is handled by `experiments/research/cloud_validation.py`. All agents are rule-based.

## Baseline Comparison

| Baseline | Avg Cost (USD) | DoW/Mixed Cost (USD) | Avg p95 (ms) | Legit Success | Faulty Blocked (N) | Rollbacks | Avg TTM (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `plain_autoscaler` | $0.00804 | $0.01540 | 448.33 ms | 90.71% | 0/0 (0.0%) | 0 | censored |
| `rules_only` | $0.00334 | $0.00317 | 388.33 ms | 90.71% | 0/0 (0.0%) | 0 | 0.0s |
| `agents_gate_only` | $0.00340 | $0.00317 | 388.33 ms | 95.81% | 30/40 (75.0%) | 0 | 0.0s |
| `full_pipeline` | $0.00339 | $0.00317 | 388.33 ms | 94.87% | 40/40 (100.0%) | 317 | 0.0s |
