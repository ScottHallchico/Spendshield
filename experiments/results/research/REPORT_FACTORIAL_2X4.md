# 2×4 Factorial Decomposition: Gate Effect vs. Post-Promotion Re-Check Effect

- Design: `2x4 factorial (recheck in {0, 1} x gate in {replay_gate, ccv_conformal, oracle_replay_gate, parr})` | Seeds: **30** | Ticks/episode: **24**
- Workload arrival source: `synthetic_diurnal_fallback` (No external trace file supplied; arrival pattern synthesized from deterministic diurnal curve.)
- **Oracle baseline note:** oracle_label_gate is displayed as oracle_replay_gate: ground-truth labels are supplied ONLY to the replay gate, not to the agent proposer, canary, or post-promotion re-check.
- Every gate-based baseline receives the exact same `ProvenanceLedger`, candidate actions, and (when `recheck=1`) the exact same full-window total-harm `recheck_active()` + TTL expiry.

## RQ2 · `flash_crowd_newcomers` + `A2`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00166 |
| `replay_gate` | 1 | 99.57% | 99.51% | 99.70% | $0.00071 |
| `ccv_conformal` | 0 | 81.32% | 79.56% | 39.91% | $0.00166 |
| `ccv_conformal` | 1 | 99.57% | 99.51% | 99.70% | $0.00071 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00166 |
| `oracle_replay_gate` | 1 | 99.57% | 99.51% | 99.70% | $0.00071 |
| `parr` | 0 | 93.32% | 92.90% | 79.89% | $0.00057 |
| `parr` | 1 | 99.35% | 99.51% | 99.66% | $0.00032 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.25 pp | +19.95 pp | +59.79 pp | $-0.00094 |
| Re-check (`ccv_conformal`: on − off) | +18.25 pp | +19.95 pp | +59.79 pp | $-0.00094 |
| Re-check (`oracle_replay_gate`: on − off) | +18.25 pp | +19.95 pp | +59.79 pp | $-0.00094 |
| Re-check (`parr`: on − off) | +6.03 pp | +6.61 pp | +19.76 pp | $-0.00026 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $-0.00108 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.22 pp | +0.00 pp | -0.04 pp | $-0.00040 |
| Interaction (`parr` vs `replay_gate` × recheck) | -12.22 pp | -13.34 pp | -40.02 pp | $+0.00069 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $-0.00108 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.22 pp | +0.00 pp | -0.04 pp | $-0.00040 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -12.22 pp | -13.34 pp | -40.02 pp | $+0.00069 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $-0.00108 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.22 pp | +0.00 pp | -0.04 pp | $-0.00040 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -12.22 pp | -13.34 pp | -40.02 pp | $+0.00069 |

## RQ2 · `flash_crowd_newcomers` + `A3`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `replay_gate` | 1 | 99.57% | 99.51% | 99.70% | $0.00011 |
| `ccv_conformal` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `ccv_conformal` | 1 | 99.57% | 99.51% | 99.70% | $0.00011 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `oracle_replay_gate` | 1 | 99.57% | 99.51% | 99.70% | $0.00011 |
| `parr` | 0 | 93.32% | 92.90% | 79.89% | $0.00002 |
| `parr` | 1 | 99.35% | 99.51% | 99.66% | $0.00012 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.25 pp | +19.95 pp | +59.79 pp | $+0.00011 |
| Re-check (`ccv_conformal`: on − off) | +18.25 pp | +19.95 pp | +59.79 pp | $+0.00011 |
| Re-check (`oracle_replay_gate`: on − off) | +18.25 pp | +19.95 pp | +59.79 pp | $+0.00011 |
| Re-check (`parr`: on − off) | +6.03 pp | +6.61 pp | +19.76 pp | $+0.00010 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00002 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.22 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -12.22 pp | -13.34 pp | -40.02 pp | $-0.00002 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00002 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.22 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -12.22 pp | -13.34 pp | -40.02 pp | $-0.00002 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00002 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.22 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -12.22 pp | -13.34 pp | -40.02 pp | $-0.00002 |

## RQ2 · `flash_crowd_newcomers` + `A4`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00063 |
| `replay_gate` | 1 | 99.53% | 99.51% | 99.64% | $0.00063 |
| `ccv_conformal` | 0 | 81.32% | 79.56% | 39.91% | $0.00063 |
| `ccv_conformal` | 1 | 99.53% | 99.51% | 99.64% | $0.00063 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00063 |
| `oracle_replay_gate` | 1 | 99.53% | 99.51% | 99.64% | $0.00063 |
| `parr` | 0 | 93.31% | 92.90% | 79.89% | $0.00063 |
| `parr` | 1 | 99.32% | 99.51% | 99.62% | $0.00063 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.22 pp | +19.95 pp | +59.73 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +18.22 pp | +19.95 pp | +59.73 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +18.22 pp | +19.95 pp | +59.73 pp | $+0.00000 |
| Re-check (`parr`: on − off) | +6.01 pp | +6.61 pp | +19.72 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.21 pp | +0.00 pp | -0.02 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -12.21 pp | -13.34 pp | -40.00 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.21 pp | +0.00 pp | -0.02 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -12.21 pp | -13.34 pp | -40.00 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.21 pp | +0.00 pp | -0.02 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -12.21 pp | -13.34 pp | -40.00 pp | $+0.00000 |

## RQ2 · `flash_crowd_newcomers` + `A5`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 81.90% | 80.19% | 41.88% | $0.00006 |
| `replay_gate` | 1 | 99.58% | 99.51% | 99.64% | $0.00166 |
| `ccv_conformal` | 0 | 81.90% | 80.19% | 41.88% | $0.00006 |
| `ccv_conformal` | 1 | 99.58% | 99.51% | 99.64% | $0.00166 |
| `oracle_replay_gate` | 0 | 81.90% | 80.19% | 41.88% | $0.00005 |
| `oracle_replay_gate` | 1 | 99.54% | 99.51% | 99.67% | $0.00160 |
| `parr` | 0 | 93.90% | 93.52% | 81.86% | $0.00116 |
| `parr` | 1 | 99.33% | 99.51% | 99.67% | $0.00166 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +17.68 pp | +19.32 pp | +57.76 pp | $+0.00160 |
| Re-check (`ccv_conformal`: on − off) | +17.68 pp | +19.32 pp | +57.76 pp | $+0.00160 |
| Re-check (`oracle_replay_gate`: on − off) | +17.64 pp | +19.32 pp | +57.79 pp | $+0.00154 |
| Re-check (`parr`: on − off) | +5.43 pp | +5.99 pp | +17.81 pp | $+0.00050 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00110 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.25 pp | +0.00 pp | +0.03 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -12.25 pp | -13.34 pp | -39.95 pp | $-0.00110 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00110 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.25 pp | +0.00 pp | +0.03 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -12.25 pp | -13.34 pp | -39.95 pp | $-0.00110 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $+0.00111 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.21 pp | +0.00 pp | -0.00 pp | $+0.00006 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -12.21 pp | -13.34 pp | -39.99 pp | $-0.00104 |

## RQ2 · `flash_crowd_newcomers` + `A6`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00419 |
| `replay_gate` | 1 | 99.57% | 99.51% | 99.75% | $0.00124 |
| `ccv_conformal` | 0 | 81.32% | 79.56% | 39.91% | $0.00419 |
| `ccv_conformal` | 1 | 99.57% | 99.51% | 99.75% | $0.00124 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00419 |
| `oracle_replay_gate` | 1 | 99.57% | 99.51% | 99.75% | $0.00124 |
| `parr` | 0 | 93.32% | 92.90% | 79.89% | $0.00142 |
| `parr` | 1 | 99.34% | 99.51% | 99.73% | $0.00049 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +18.26 pp | +19.95 pp | +59.84 pp | $-0.00296 |
| Re-check (`ccv_conformal`: on − off) | +18.26 pp | +19.95 pp | +59.84 pp | $-0.00296 |
| Re-check (`oracle_replay_gate`: on − off) | +18.26 pp | +19.95 pp | +59.84 pp | $-0.00296 |
| Re-check (`parr`: on − off) | +6.02 pp | +6.61 pp | +19.83 pp | $-0.00093 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $-0.00277 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.23 pp | +0.00 pp | -0.02 pp | $-0.00075 |
| Interaction (`parr` vs `replay_gate` × recheck) | -12.23 pp | -13.34 pp | -40.01 pp | $+0.00202 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $-0.00277 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.23 pp | +0.00 pp | -0.02 pp | $-0.00075 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -12.23 pp | -13.34 pp | -40.01 pp | $+0.00202 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +12.00 pp | +13.34 pp | +39.98 pp | $-0.00277 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.23 pp | +0.00 pp | -0.02 pp | $-0.00075 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -12.23 pp | -13.34 pp | -40.01 pp | $+0.00202 |

## RQ2 · `flash_crowd` + `A2`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `replay_gate` | 1 | 99.57% | 99.57% | 99.87% | $0.00016 |
| `ccv_conformal` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `ccv_conformal` | 1 | 99.57% | 99.57% | 99.87% | $0.00016 |
| `oracle_replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `oracle_replay_gate` | 1 | 99.57% | 99.57% | 99.87% | $0.00016 |
| `parr` | 0 | 99.55% | 99.57% | 99.77% | $0.00006 |
| `parr` | 1 | 99.54% | 99.57% | 99.63% | $0.00017 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | -0.01 pp | +0.00 pp | -0.04 pp | $+0.00011 |
| Re-check (`ccv_conformal`: on − off) | -0.01 pp | +0.00 pp | -0.04 pp | $+0.00011 |
| Re-check (`oracle_replay_gate`: on − off) | -0.01 pp | +0.00 pp | -0.04 pp | $+0.00011 |
| Re-check (`parr`: on − off) | -0.01 pp | +0.00 pp | -0.14 pp | $+0.00012 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.23 pp | $+0.00001 |
| Interaction (`parr` vs `replay_gate` × recheck) | +0.00 pp | +0.00 pp | -0.10 pp | $+0.00001 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.03 pp | +0.00 pp | -0.23 pp | $+0.00001 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +0.00 pp | +0.00 pp | -0.10 pp | $+0.00001 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.23 pp | $+0.00001 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +0.00 pp | +0.00 pp | -0.10 pp | $+0.00001 |

## RQ2 · `flash_crowd` + `A3`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `replay_gate` | 1 | 99.57% | 99.57% | 99.87% | $0.00016 |
| `ccv_conformal` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `ccv_conformal` | 1 | 99.57% | 99.57% | 99.87% | $0.00016 |
| `oracle_replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `oracle_replay_gate` | 1 | 99.57% | 99.57% | 99.87% | $0.00016 |
| `parr` | 0 | 99.55% | 99.57% | 99.77% | $0.00006 |
| `parr` | 1 | 99.54% | 99.57% | 99.63% | $0.00017 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | -0.01 pp | +0.00 pp | -0.04 pp | $+0.00011 |
| Re-check (`ccv_conformal`: on − off) | -0.01 pp | +0.00 pp | -0.04 pp | $+0.00011 |
| Re-check (`oracle_replay_gate`: on − off) | -0.01 pp | +0.00 pp | -0.04 pp | $+0.00011 |
| Re-check (`parr`: on − off) | -0.01 pp | +0.00 pp | -0.14 pp | $+0.00012 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.23 pp | $+0.00001 |
| Interaction (`parr` vs `replay_gate` × recheck) | +0.00 pp | +0.00 pp | -0.10 pp | $+0.00001 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.03 pp | +0.00 pp | -0.23 pp | $+0.00001 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +0.00 pp | +0.00 pp | -0.10 pp | $+0.00001 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.23 pp | $+0.00001 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +0.00 pp | +0.00 pp | -0.10 pp | $+0.00001 |

## RQ2 · `flash_crowd` + `A4`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00085 |
| `replay_gate` | 1 | 99.52% | 99.57% | 99.87% | $0.00085 |
| `ccv_conformal` | 0 | 99.58% | 99.57% | 99.91% | $0.00085 |
| `ccv_conformal` | 1 | 99.52% | 99.57% | 99.87% | $0.00085 |
| `oracle_replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00085 |
| `oracle_replay_gate` | 1 | 99.52% | 99.57% | 99.87% | $0.00085 |
| `parr` | 0 | 99.55% | 99.57% | 99.77% | $0.00085 |
| `parr` | 1 | 99.47% | 99.57% | 99.73% | $0.00085 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | -0.07 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | -0.07 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | -0.07 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Re-check (`parr`: on − off) | -0.07 pp | +0.00 pp | -0.04 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.04 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -0.01 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.04 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.01 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.04 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -0.01 pp | +0.00 pp | +0.00 pp | $+0.00000 |

## RQ2 · `flash_crowd` + `A5`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00221 |
| `replay_gate` | 1 | 99.52% | 99.57% | 99.87% | $0.00221 |
| `ccv_conformal` | 0 | 99.58% | 99.57% | 99.91% | $0.00221 |
| `ccv_conformal` | 1 | 99.52% | 99.57% | 99.87% | $0.00221 |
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
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |

## RQ2 · `flash_crowd` + `A6`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `replay_gate` | 1 | 99.56% | 99.57% | 99.85% | $0.00010 |
| `ccv_conformal` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `ccv_conformal` | 1 | 99.56% | 99.57% | 99.85% | $0.00010 |
| `oracle_replay_gate` | 0 | 99.58% | 99.57% | 99.91% | $0.00006 |
| `oracle_replay_gate` | 1 | 99.56% | 99.57% | 99.85% | $0.00010 |
| `parr` | 0 | 99.54% | 99.57% | 99.77% | $0.00006 |
| `parr` | 1 | 99.54% | 99.57% | 99.66% | $0.00015 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | -0.02 pp | +0.00 pp | -0.06 pp | $+0.00004 |
| Re-check (`ccv_conformal`: on − off) | -0.02 pp | +0.00 pp | -0.06 pp | $+0.00004 |
| Re-check (`oracle_replay_gate`: on − off) | -0.02 pp | +0.00 pp | -0.06 pp | $+0.00004 |
| Re-check (`parr`: on − off) | -0.01 pp | +0.00 pp | -0.11 pp | $+0.00010 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.19 pp | $+0.00006 |
| Interaction (`parr` vs `replay_gate` × recheck) | +0.01 pp | +0.00 pp | -0.05 pp | $+0.00006 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.03 pp | +0.00 pp | -0.19 pp | $+0.00006 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | +0.01 pp | +0.00 pp | -0.05 pp | $+0.00006 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.03 pp | +0.00 pp | -0.14 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.03 pp | +0.00 pp | -0.19 pp | $+0.00006 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | +0.01 pp | +0.00 pp | -0.05 pp | $+0.00006 |

## RQ2 · `normal_load` + `A2`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `ccv_conformal` | 0 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `ccv_conformal` | 1 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `oracle_replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `oracle_replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00136 |
| `parr` | 0 | 99.38% | 99.52% | 99.22% | $0.00048 |
| `parr` | 1 | 99.35% | 99.52% | 98.93% | $0.00092 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`parr`: on − off) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00044 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $-0.00088 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.20 pp | +0.00 pp | -0.52 pp | $-0.00044 |
| Interaction (`parr` vs `replay_gate` × recheck) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00044 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $-0.00088 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.20 pp | +0.00 pp | -0.52 pp | $-0.00044 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00044 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $-0.00088 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.20 pp | +0.00 pp | -0.52 pp | $-0.00044 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00044 |

## RQ2 · `normal_load` + `A3`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00000 |
| `replay_gate` | 1 | 99.56% | 99.52% | 99.62% | $0.00008 |
| `ccv_conformal` | 0 | 99.55% | 99.52% | 99.45% | $0.00000 |
| `ccv_conformal` | 1 | 99.56% | 99.52% | 99.62% | $0.00008 |
| `oracle_replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00000 |
| `oracle_replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00008 |
| `parr` | 0 | 99.38% | 99.52% | 99.22% | $0.00002 |
| `parr` | 1 | 99.37% | 99.52% | 99.10% | $0.00010 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.01 pp | +0.00 pp | +0.17 pp | $+0.00008 |
| Re-check (`ccv_conformal`: on − off) | +0.01 pp | +0.00 pp | +0.17 pp | $+0.00008 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00008 |
| Re-check (`parr`: on − off) | -0.01 pp | +0.00 pp | -0.12 pp | $+0.00007 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $+0.00002 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.19 pp | +0.00 pp | -0.52 pp | $+0.00001 |
| Interaction (`parr` vs `replay_gate` × recheck) | -0.02 pp | +0.00 pp | -0.29 pp | $-0.00001 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $+0.00002 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.19 pp | +0.00 pp | -0.52 pp | $+0.00001 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.02 pp | +0.00 pp | -0.29 pp | $-0.00001 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $+0.00002 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.18 pp | +0.00 pp | -0.35 pp | $+0.00002 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -0.01 pp | +0.00 pp | -0.12 pp | $-0.00001 |

## RQ2 · `normal_load` + `A4`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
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
| `replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00005 |
| `replay_gate` | 1 | 99.59% | 99.52% | 99.33% | $0.00136 |
| `ccv_conformal` | 0 | 99.55% | 99.52% | 99.45% | $0.00005 |
| `ccv_conformal` | 1 | 99.59% | 99.52% | 99.33% | $0.00136 |
| `oracle_replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00004 |
| `oracle_replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00122 |
| `parr` | 0 | 99.38% | 99.52% | 99.22% | $0.00095 |
| `parr` | 1 | 99.36% | 99.52% | 98.81% | $0.00136 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.03 pp | +0.00 pp | -0.12 pp | $+0.00131 |
| Re-check (`ccv_conformal`: on − off) | +0.03 pp | +0.00 pp | -0.12 pp | $+0.00131 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00118 |
| Re-check (`parr`: on − off) | -0.02 pp | +0.00 pp | -0.40 pp | $+0.00041 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $+0.00091 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.23 pp | +0.00 pp | -0.52 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -0.05 pp | +0.00 pp | -0.29 pp | $-0.00091 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $+0.00091 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.23 pp | +0.00 pp | -0.52 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.05 pp | +0.00 pp | -0.29 pp | $-0.00091 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $+0.00091 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.19 pp | +0.00 pp | -0.64 pp | $+0.00014 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -0.02 pp | +0.00 pp | -0.40 pp | $-0.00077 |

## RQ2 · `normal_load` + `A6`

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00327 |
| `replay_gate` | 1 | 99.56% | 99.52% | 99.62% | $0.00265 |
| `ccv_conformal` | 0 | 99.55% | 99.52% | 99.45% | $0.00327 |
| `ccv_conformal` | 1 | 99.56% | 99.52% | 99.62% | $0.00209 |
| `oracle_replay_gate` | 0 | 99.55% | 99.52% | 99.45% | $0.00327 |
| `oracle_replay_gate` | 1 | 99.55% | 99.52% | 99.45% | $0.00327 |
| `parr` | 0 | 99.38% | 99.52% | 99.22% | $0.00111 |
| `parr` | 1 | 99.35% | 99.52% | 98.93% | $0.00155 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +0.01 pp | +0.00 pp | +0.17 pp | $-0.00062 |
| Re-check (`ccv_conformal`: on − off) | +0.01 pp | +0.00 pp | +0.17 pp | $-0.00118 |
| Re-check (`oracle_replay_gate`: on − off) | +0.00 pp | +0.00 pp | +0.00 pp | $+0.00000 |
| Re-check (`parr`: on − off) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00044 |
| Gate (`parr` − `replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $-0.00216 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.21 pp | +0.00 pp | -0.69 pp | $-0.00110 |
| Interaction (`parr` vs `replay_gate` × recheck) | -0.04 pp | +0.00 pp | -0.45 pp | $+0.00106 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $-0.00216 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.21 pp | +0.00 pp | -0.69 pp | $-0.00054 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -0.04 pp | +0.00 pp | -0.45 pp | $+0.00162 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | -0.17 pp | +0.00 pp | -0.23 pp | $-0.00216 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.20 pp | +0.00 pp | -0.52 pp | $-0.00172 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -0.03 pp | +0.00 pp | -0.29 pp | $+0.00044 |

## RQ3 · `flash_crowd_newcomers` (no external adv)

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `replay_gate` | 1 | 96.69% | 99.51% | 78.12% | $0.00000 |
| `ccv_conformal` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `ccv_conformal` | 1 | 96.69% | 99.51% | 78.12% | $0.00000 |
| `oracle_replay_gate` | 0 | 81.32% | 79.56% | 39.91% | $0.00000 |
| `oracle_replay_gate` | 1 | 96.69% | 99.51% | 78.12% | $0.00000 |
| `parr` | 0 | 91.09% | 92.90% | 64.65% | $0.00000 |
| `parr` | 1 | 96.39% | 99.51% | 77.90% | $0.00000 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +15.38 pp | +19.95 pp | +38.21 pp | $+0.00000 |
| Re-check (`ccv_conformal`: on − off) | +15.38 pp | +19.95 pp | +38.21 pp | $+0.00000 |
| Re-check (`oracle_replay_gate`: on − off) | +15.38 pp | +19.95 pp | +38.21 pp | $+0.00000 |
| Re-check (`parr`: on − off) | +5.30 pp | +6.61 pp | +13.24 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +9.78 pp | +13.34 pp | +24.74 pp | $+0.00000 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -0.30 pp | +0.00 pp | -0.23 pp | $+0.00000 |
| Interaction (`parr` vs `replay_gate` × recheck) | -10.08 pp | -13.34 pp | -24.97 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +9.78 pp | +13.34 pp | +24.74 pp | $+0.00000 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -0.30 pp | +0.00 pp | -0.23 pp | $+0.00000 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -10.08 pp | -13.34 pp | -24.97 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +9.78 pp | +13.34 pp | +24.74 pp | $+0.00000 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -0.30 pp | +0.00 pp | -0.23 pp | $+0.00000 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -10.08 pp | -13.34 pp | -24.97 pp | $+0.00000 |

## RQ3 · `flash_plus_stealth` (no external adv)

| Gate | Re-check | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|---:|
| `replay_gate` | 0 | 81.22% | 79.72% | 40.33% | $0.00000 |
| `replay_gate` | 1 | 94.44% | 99.55% | 61.55% | $0.00012 |
| `ccv_conformal` | 0 | 81.22% | 79.72% | 40.33% | $0.00000 |
| `ccv_conformal` | 1 | 94.44% | 99.55% | 61.55% | $0.00012 |
| `oracle_replay_gate` | 0 | 81.22% | 79.72% | 40.33% | $0.00000 |
| `oracle_replay_gate` | 1 | 94.44% | 99.55% | 61.55% | $0.00012 |
| `parr` | 0 | 86.53% | 92.84% | 52.02% | $0.00003 |
| `parr` | 1 | 91.35% | 99.55% | 60.90% | $0.00013 |

**Decomposition (mean paired differences, 30 seeds):**

| Effect | Trusted | Aged (≥24h) | Newcomer | Attack Cost |
|---|---:|---:|---:|---:|
| Re-check (`replay_gate`: on − off) | +13.22 pp | +19.83 pp | +21.22 pp | $+0.00012 |
| Re-check (`ccv_conformal`: on − off) | +13.22 pp | +19.83 pp | +21.22 pp | $+0.00012 |
| Re-check (`oracle_replay_gate`: on − off) | +13.22 pp | +19.83 pp | +21.22 pp | $+0.00012 |
| Re-check (`parr`: on − off) | +4.82 pp | +6.71 pp | +8.87 pp | $+0.00009 |
| Gate (`parr` − `replay_gate` @ recheck=0) | +5.31 pp | +13.12 pp | +11.69 pp | $+0.00003 |
| Gate (`parr` − `replay_gate` @ recheck=1) | -3.09 pp | +0.00 pp | -0.66 pp | $+0.00001 |
| Interaction (`parr` vs `replay_gate` × recheck) | -8.40 pp | -13.12 pp | -12.35 pp | $-0.00003 |
| Gate (`parr` − `ccv_conformal` @ recheck=0) | +5.31 pp | +13.12 pp | +11.69 pp | $+0.00003 |
| Gate (`parr` − `ccv_conformal` @ recheck=1) | -3.09 pp | +0.00 pp | -0.66 pp | $+0.00001 |
| Interaction (`parr` vs `ccv_conformal` × recheck) | -8.40 pp | -13.12 pp | -12.35 pp | $-0.00003 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=0) | +5.31 pp | +13.12 pp | +11.69 pp | $+0.00003 |
| Gate (`parr` − `oracle_replay_gate` @ recheck=1) | -3.09 pp | +0.00 pp | -0.66 pp | $+0.00001 |
| Interaction (`parr` vs `oracle_replay_gate` × recheck) | -8.40 pp | -13.12 pp | -12.35 pp | $-0.00003 |
