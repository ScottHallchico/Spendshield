# SpendShield Experiment Results

- Total simulated runs: **240** (10 runs × 6 scenarios × 4 baselines)
- DoW/Mixed cost reduction (Full Pipeline vs Plain Autoscaler): **93.88%**
- Full Pipeline average legitimate request success: **93.37%**
- Harmful injected actions blocked (Full Pipeline): **100.0%** (vs Gate-Only: **75.0%**)
- Replay Calibration MAPE: cost **2.61%**, p95 latency **3.52%**

## Baseline Comparison

| Baseline | Avg Cost (USD) | DoW/Mixed Cost (USD) | Avg p95 (ms) | Legit Success | Harmful Actions Blocked |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | $0.00171 | $0.00343 | 453.03 ms | 90.66% | 0.0% |
| `rules_only` | $0.00057 | $0.00038 | 372.5 ms | 91.12% | 0.0% |
| `agents_gate_only` | $0.00043 | $0.00021 | 314.05 ms | 90.77% | 75.0% |
| `full_pipeline` | $0.00043 | $0.00021 | 313.77 ms | 93.37% | 100.0% |
