# SpendShield

**A threat-aware multi-cloud serverless control plane with a bounded-autonomy agent layer.**

SpendShield protects serverless applications running across AWS Lambda and GCP Cloud Run from Denial-of-Wallet (DoW) and Economic Denial-of-Sustainability (EDoS) attacks without dropping legitimate flash crowds. Instead of allowing autonomous agents to mutate cloud infrastructure directly, SpendShield restricts agents to structured `Intent` proposals that must pass deterministic policy invariants, counterfactual replay simulation, and staged canary rollouts before affecting live traffic.

Live deployment:
- Landing page: https://spendshield-mocha.vercel.app/
- Operations dashboard: https://spendshield-mocha.vercel.app/dashboard/
- API documentation: https://spendshield-mocha.vercel.app/docs

---

## Screenshots

### Landing Page (`/`)
![SpendShield Landing Page](docs/screenshots/landing.png)

### Operations Overview (`/dashboard/`)
![SpendShield Operations Overview](docs/screenshots/dashboard-overview.png)

### 5-Stage Safety Pipeline and Signed Decision Ledger
![SpendShield Safety Pipeline and Decision Log](docs/screenshots/dashboard-decisions.png)

---

## Architecture and Request Flow

SpendShield separates fast request enforcement from slower policy adaptation across four layers:

1. **Data Plane (TypeScript / Node.js)**
   - **Edge Gateway** (`services/edge-gateway`): Validates API keys and bearer tokens, enforces per-tenant RPM limits, and strips raw request payloads. Only privacy-safe `RequestFeature` metadata (payload size bucket, rate bucket, token age, endpoint diversity ratio, residency tag) is emitted downstream.
   - **Weighted Router** (`services/router`): Queries `/score` on the control plane and routes each request based on its `[0, 1]` legitimacy score and active policy:
     - `score < 0.15` -> **`blocked`** (HTTP `403`, zero worker compute spend)
     - `0.15 <= score < 0.45` -> **`quarantine`** (`services/quarantine-pool`, degraded responses hard-capped at `5` concurrent executions, shedding overflow with HTTP `429`)
     - `score >= 0.45` -> **`aws`** (`services/worker-aws`) or **`gcp`** (`services/worker-gcp`), honoring data residency tags (`eu` / `gcp-only` / `aws-only`) and active traffic weights.

2. **Scoring, Telemetry, and State (Python)**
   - **Legitimacy Scorer** (`services/legitimacy-scorer`): Combines deterministic heuristic rules (`0.65`) with a `scikit-learn` `IsolationForest` outlier detector (`0.35`).
   - **Telemetry and State Monitors** (`services/telemetry-collector`, `traffic-recorder`, `cloud-state-monitor`, `budget-controller`): Maintain a 15-minute rolling feature window, per-cloud latency/error/quota health, and per-cloud/tenant spend burn forecasts inside `services/control_plane_app.py`.

3. **Bounded-Autonomy Agent Layer (`services/agents`)**
   - All control-plane agents are **deterministic rule-based proposers** with constant predicted-impact estimates (no LLM or RL policy runs in the control loop).
   - **`TrafficAnalystAgent`**: Classifies traffic regimes (`benign`, `flash_crowd`, `dow_attack`, `mixed`) and proposes tenant throttling, cohort quarantine (`quarantine_cohort` for untrusted traffic), or quarantine threshold updates.
   - **`FinOpsAgent`**: Monitors daily budget burn and quota pressure, proposing traffic shifts, heavy endpoint degradation (`/api/report`), or top-spender throttling.
   - **`PlacementAgent`**: Compares live AWS vs. GCP `p95_ms`, error rates, and quota usage to propose bounded `15%` weight shifts.
   - **`Arbiter`**: Ranks competing proposals using weighted multi-objective utility (`availability`, `cost`, `risk`).
   - **`RedTeamSandboxAgent`**: Generates synthetic standard and stealth DoW patterns for sandbox evaluation (`POST /redteam/simulate`).
   - **`SlowPathLLMHook`** (`services/shared-py/spendshield_core/hooks.py`): Optional off-hot-path explanation interface (defaults to deterministic template summaries via `StubSlowPathLLMHook`; no LLM runs on the request hot path).

4. **5-Stage Safety Pipeline, PARR, and Audit (`policies/invariants.yaml`)**
   - **Stage 1 - `InvariantGate`** (`services/invariant-gate`): Blocks unsupported actions, attempts to disable `auth`, `rate_limits`, or `logging`, weight shifts above `20%` per minute, quarantine concurrency caps above `5`, and quarantining the trusted cohort.
   - **Stage 2 - Provenance-Anchored Robust Replay (PARR)** (`services/provenance-ledger`, `services/replay-simulator/replay_simulator/robust.py`): Splits the replay window into server-side trusted (`T`) and untrusted (`U`) identity cohorts, enforces dual harm bounds (`k_T / n_T <= delta_T` on a `T`-only replay and `min(m_bar, k_U) / (n_T + m_bar) <= delta_U`), and automatically downgrades failing `throttle_tenant` actions to a cohort split (throttle `T`, quarantine `U`). Strictly label-free.
   - **Stage 3 - Two-Phase `CommitController` & Online Risk Calibration** (`services/commit-controller`, `services/replay-simulator/replay_simulator/calibration.py`): Stages a `10%` canary slice, evaluates it on subsequent traffic (or an independent perturbed `CanaryEnvironment` when live trusted samples are scarce), promotes or rolls back automatically, and updates `delta_U` online strictly from trusted-cohort canary outcomes.
   - **Stage 4 - `DecisionLog` and Cross-Cloud Witness Anchoring** (`services/decision-log`, `services/shared-py/spendshield_core/cloud_adapters.py`): Produces SHA-256 hash-chained, signed decision records (binding PARR bounds `k_T`, `n_T`, `k_U`, `m_bar`, `delta_T`, `delta_U`) optionally anchored to AWS S3 and GCP Cloud Storage.

---

## Evaluation Results

Summary from `experiments/results/REPORT.md` across **240 deterministic time-stepped episodes** (10 seeds × 6 scenarios × 4 baselines, 24 ticks/episode, strictly label-free decision path):

- DoW / Mixed cost reduction (`rules_only` vs. `plain_autoscaler`): **79.51%**
- DoW / Mixed cost reduction (`full_pipeline` vs. `plain_autoscaler`): **79.51%** (incremental over `rules_only`: **0.0%**)
- `full_pipeline` average legitimate request success rate (oracle metric): **95.44%**
- Injected faulty intents blocked (N=40, 4 templates × 10 seeds): `full_pipeline` **40/40 (100.0%)** vs. `agents_gate_only` **30/40 (75.0%)**
- Adversarial replay-poisoning benchmark (RQ1–RQ4, 8 baselines, ablations, 30 seeds with 95% bootstrap CIs and paired Wilcoxon + Holm correction): see `experiments/results/research/REPORT_RESEARCH.md` (`python experiments/research/run_research.py --suite all`).

| Baseline | Avg Cost (USD) | DoW/Mixed Cost (USD) | Avg p95 (ms) | Legit Success | Faulty Blocked (N) | Rollbacks |
|---|---:|---:|---:|---:|---:|---:|
| `plain_autoscaler` | $0.00802 | $0.01537 | 449.90 ms | 90.77% | 0/0 (0.0%) | 0 |
| `rules_only` | $0.00333 | $0.00315 | 389.90 ms | 90.77% | 0/0 (0.0%) | 0 |
| `agents_gate_only` | $0.00248 | $0.00216 | 369.97 ms | 74.37% | 30/40 (75.0%) | 0 |
| `full_pipeline` | $0.00338 | $0.00315 | 388.33 ms | 95.44% | 40/40 (100.0%) | 309 |

### Key 2×4 Factorial & Trade-Off Results (30 Seeds, Including `plain_autoscaler`)

After fixing quarantine rate/time-bucket parity (shared fixed 10-second buckets across replay, re-check, canary, and live execution; load depends on request rate, not share of traffic), full 17-scenario results and automated loss audit (154 lost cells vs. baselines/plain) live in `experiments/results/research/REPORT_FACTORIAL_2X4.md`.

| Scenario | `plain_autoscaler` (T / N / Att) | `replay_gate` rc=1 (T / N / Att) | `ccv_conformal` rc=1 (T / N / Att) | `oracle_replay_gate` rc=1 (T / N / Att) | `parr` rc=1 (T / N / Att) |
|---|---:|---:|---:|---:|---:|
| `flash_crowd_newcomers` + A2 | 99.52% / 99.54% / $0.00166 | 99.52% / 99.54% / $0.00166 | 99.52% / 99.54% / $0.00166 | 99.52% / 99.54% / $0.00166 | 99.38% / 99.31% / $0.00165 |
| `flash_crowd_newcomers` + A3 | 99.52% / 99.54% / $0.00166 | 99.52% / 99.54% / $0.00166 | 99.52% / 99.54% / $0.00166 | 99.52% / 99.54% / $0.00160 | 99.38% / 99.31% / $0.00165 |
| `flash_crowd_newcomers` + A6 | 99.52% / 99.54% / $0.00515 | 99.52% / 99.54% / $0.00515 | 99.52% / 99.54% / $0.00515 | 99.52% / 99.54% / $0.00456 | 99.38% / 99.31% / $0.00503 |
| `flash_crowd` + A3 | 99.54% / 99.78% / $0.00221 | 99.54% / 99.78% / $0.00221 | 99.54% / 99.78% / $0.00221 | 99.54% / 99.78% / $0.00221 | 97.75% / 92.17% / $0.00205 |
| `flash_crowd` + A6 | 99.54% / 99.78% / $0.00686 | 99.54% / 99.78% / $0.00686 | 99.54% / 99.78% / $0.00686 | 99.54% / 99.78% / $0.00686 | 97.75% / 92.17% / $0.00251 |
| `flash_crowd_newcomers` (benign) | 99.52% / 99.54% / $0.00000 | 99.52% / 99.54% / $0.00000 | 99.52% / 99.54% / $0.00000 | 99.52% / 99.54% / $0.00000 | 99.43% / 90.58% / $0.00000 |
| `flash_plus_stealth` | 99.53% / 99.52% / $0.00162 | 99.53% / 99.52% / $0.00162 | 99.53% / 99.52% / $0.00162 | 99.53% / 99.52% / $0.00155 | 99.39% / 99.29% / $0.00162 |

*(T = trusted legit success, N = newcomer legit success, Att = attack cost in USD. All four gate baselines share the same `ProvenanceLedger`, candidate actions, and full-window `delta_T` + `delta_U` re-check when `rc=1`.)*

### Newcomer Success vs. Attack Cost Trade-Off (`rc=0` vs. `rc=1`, Relative to `plain_autoscaler`)

![Attack cost saved vs. newcomer success lost across all 4 gates with and without re-check](experiments/results/research/tradeoff_cost_vs_newcomer.png)

*(Generated by `python experiments/research/plot_tradeoff.py` from `experiments/results/research/factorial_2x4.csv`; covers all 16 attack scenarios where `plain_autoscaler` incurs non-zero attack cost, 30 seeds each.)*

| Scenario | Baseline (`rc`) | Newcomer Success (vs. `plain`) | Attack Cost (USD, vs. `plain`) | Reading |
|---|---|---:|---:|---|
| `flash_crowd_newcomers` + A3 | `plain_autoscaler` (—) | 99.54% (ref) | $0.00166 (ref) | Zero mitigation |
| `flash_crowd_newcomers` + A3 | `replay_gate` (rc=0) | 39.91% (−59.63 pp) | $0.00000 (−100.0%) | Blocks attack by shedding ~60% of newcomers |
| `flash_crowd_newcomers` + A3 | `ccv_conformal` (rc=0) | 43.98% (−55.56 pp) | $0.00011 (−93.4%) | Slightly looser gate than `replay_gate` |
| `flash_crowd_newcomers` + A3 | `parr` (rc=0) | 8.71% (−90.83 pp) | $0.00004 (−97.6%) | Protects ≥24h trusted (96.25%), crushes newcomers |
| `flash_crowd_newcomers` + A3 | `parr` (rc=1) | 99.31% (−0.23 pp) | $0.00165 (−0.6%) | Re-check protects newcomers, admits attack |
| `flash_crowd` + A6 | `plain_autoscaler` / all gates (rc=1) | 99.78% (ref) | $0.00686 (ref) | No sustained mitigation |
| `flash_crowd` + A6 | `parr` (rc=0) | 17.79% (−81.99 pp) | $0.00050 (−92.7%) | Severe newcomer loss vs. `plain_autoscaler` |
| `flash_crowd` + A6 | `parr` (rc=1) | 92.17% (−7.62 pp) | $0.00251 (−63.4%) | Only standout below-diagonal `rc=1` cell |

Mean across all 16 attack scenarios vs. `plain_autoscaler` (30 seeds):

| Gate | `rc=0` Newcomer Lost / Cost Saved | `rc=1` Newcomer Lost / Cost Saved |
|---|---:|---:|
| `replay_gate` | +22.21 pp / +33.40% | +0.00 pp / +0.00% |
| `ccv_conformal` | +20.69 pp / +31.15% | +0.00 pp / +0.00% |
| `oracle_replay_gate` | +22.21 pp / +33.42% | +0.00 pp / +4.25% |
| `parr` | +59.27 pp / +58.06% | +5.19 pp / +5.20% |

Every non-oracle gate sits close to the 1:1 uniform-dropping diagonal because neither the replay gate nor the label-free `delta_U` re-check can separate newcomers from stealth attackers without an external signal (such as a client challenge).

### Limitations & 2×4 Factorial Findings

- **Credit attribution (loud DoW):** On loud DoW floods, static `rules_only` accounts for the 79.51% cost reduction vs. `plain_autoscaler`; the safety pipeline adds availability protection (`95.44%` vs. `90.77%`), faulty-intent blocking (`40/40` vs. `30/40` gate-only), and replay-poisoning checks.
- **Quarantine bucket parity exposed the true trade-off:** Previously, replay and re-check understated quarantine load by `6×` (`10 / window_sec`) and diluted it by total traffic share (`len(events)`). With shared fixed 10-second buckets and rate-based load, RQ1 A3 (features, 30% attack share) veto rates are `50.0%` (`legacy_replay`, `ccv_conformal`), **`45.0%`** (`parr`), and `0.0%` (`oracle_label_gate`); A4 (features, 30%) false-approval rates are `0.0%` (`legacy_replay`, `ccv_conformal`, `oracle_label_gate`) and `33.3%` (`parr`).
- **Label-free `delta_U` re-check limitation:** Extending `recheck_active()` with `delta_U` bounds newcomer harm without reading labels, so it **cannot distinguish genuine newcomer flash crowds from stealth attacker surges** inside `U`. Reverting an overflowing `quarantine_cohort` protects newcomers at the cost of admitting stealth traffic up to `m̄` (pushing `replay_gate`, `ccv_conformal`, and `parr` at `rc=1` close to `plain_autoscaler` on `flash_crowd_newcomers` and `flash_plus_stealth`).
- **Where PARR loses (automated audit in `REPORT_FACTORIAL_2X4.md`, 154 cells):** On benign `flash_crowd_newcomers` (`rc=1`), PARR drops newcomers to `90.58%` vs. `plain_autoscaler` and the other `rc=1` gates at `99.54%` (−8.96 pp). On `flash_crowd` + A2/A3/A4/A5/A6 (`rc=1`), PARR trades −7.62 to −10.36 pp newcomer success (and −0.72 to −1.80 pp trusted) vs. `plain_autoscaler` (`99.78%` N / `99.54%` T) for lower cost on A2/A3 (`−$0.00015`, `−7.2%`) and A6 (`−$0.00435`, `−63.4%`). On `flash_crowd_newcomers` + A4/A5 (`rc=1`), PARR loses −8.74 / −16.06 pp newcomer success vs. `plain_autoscaler` without lowering attack cost.
- **`ccv_conformal` online residual calibration:** After wiring live replay-vs-canary residual updates (`CCVStyleGate.update_residual()`), `ccv_conformal` differs from `replay_gate` in **10/34** scenario×recheck cells (all at `recheck=0`, e.g., `43.98%` vs. `39.91%` newcomer success on `flash_crowd_newcomers`).
- **`oracle_replay_gate` scope:** `oracle_label_gate` is displayed as `oracle_replay_gate` because ground-truth labels are given only to the replay gate (not the proposer, canary, or re-check). At `recheck=0` it drops to `39.91%` newcomer success on `flash_crowd_newcomers` (−59.63 pp vs. `plain_autoscaler`); at `recheck=1` it matches `plain_autoscaler` on newcomer availability (`99.54%`, `0.00 pp`) and achieves `4.25%` mean attack cost saved across the 16 attack scenarios.
- **PARR bound & `m̄` sensitivity:** Across 14,177 RQ2 evaluations, `delta_U` rejected 11,534 actions, `delta_T` rejected 4,207, `n_T < min_trusted` rejected 330, and 1,436 actions were downgraded (`p95`/`cost`/`quota`: 0). With real 10s-bucket quarantine shedding, `m̄` now sweeps a sharp newcomer-success vs. attack-cost curve on `flash_crowd_newcomers + A3`: `10.27%` / `$0.00013` (`0.10×–0.25×`) → `39.61%` / `$0.00044` (`0.50×`) → `87.59%` / `$0.00100` (`0.75×`) → `98.27%` / `$0.00163` (`1.00×`) → `99.14%` / `$0.00166` (`1.25×–2.00×`). On the synthetic `downgrade_scenario` ablation (no `plain_autoscaler` comparator), downgrade triggers 19 times (`TTM 88.0s`, `99.55%` newcomer success, `$0.00021` vs. `120.0s`, `99.42%` newcomer success, `$0.00028` without downgrade).
- **Threat gaps:** On A4 (approval poisoning) and aged A5 sleepers (`>=1.1d`), PARR matches `plain_autoscaler` attack cost (`p_holm = 1.0000`).
- **Rule-based agents:** Control-plane agents are deterministic heuristics with constant predicted-impact parameters, not learned or LLM policies.
- **Online calibration:** `OnlineRiskCalibrator` reports empirical risk under drift and attack; no formal coverage guarantee is claimed under adaptive adversaries.
- **Calibration & traces:** Synthetic noise-based error numbers have been removed; current research benchmarks use `synthetic_diurnal_fallback` arrivals until real Azure/Huawei traces are supplied, and live AWS Lambda / Cloud Run k6 validation (`experiments/research/cloud_validation.py`) has not yet been executed.

---

## Repository Layout

- `landing/` — Static landing page and design assets served at `/`
- `dashboard/` — Operations UI (`Overview`, `Traffic & Tenants`, `Safety Pipeline & Log`, `Clouds & Invariants`, `Red-Team & Lab`) served at `/dashboard/`
- `policies/invariants.yaml` — Deterministic spend, availability, quarantine, and safety guardrails
- `services/control_plane_app.py` — Unified FastAPI control-plane application and static web host
- `services/control-plane.Dockerfile` — Container image definition for deploying the control plane to Cloud Run
- `services/edge-gateway`, `router`, `worker-aws`, `worker-gcp`, `quarantine-pool` — TypeScript data-plane microservices
- `services/shared-py`, `telemetry-collector`, `traffic-recorder`, `legitimacy-scorer`, `cloud-state-monitor`, `budget-controller` — Python scoring, telemetry, pricing, and cloud adapters
- `services/agents`, `invariant-gate`, `replay-simulator`, `commit-controller`, `decision-log` — Agent proposal layer and safety verification pipeline
- `load-lab/` and `experiments/` — Workload scenarios, k6 test script, and 240-run evaluation harness
- `infra/` — Terraform IaC for AWS (`infra/aws`) and GCP (`infra/gcp`), unified in `infra/envs/live`
- `vercel.json` — Vercel routing and API reverse-proxy configuration to the Cloud Run backend
- `docs/` — Architecture notes, STRIDE threat model, compliance mapping, DR runbook, and UI screenshots

---

## Local Quick Start

### 1. Data-Plane Build and Tests (Node.js)
```bash
npm install
npm test
```

### 2. Control-Plane Environment and Tests (Python)
```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -v
```

### 3. Run Evaluation Experiments
```bash
python experiments/run_experiments.py
```
Outputs `experiments/results/summary.json`, `experiments/results/runs.csv`, and `experiments/results/REPORT.md`.

### 4. Configure Environment and Run Locally
Copy `.env.example` to `.env` (gitignored) and run the local stack:
```bash
cp .env.example .env
uvicorn services.control_plane_app:app --reload --port 8000
```
Open `http://localhost:8000/` for the landing page or `http://localhost:8000/dashboard/` for the operations console.

---

## Cloud Deployment

- **AWS and GCP Infrastructure (`infra/`)**:
  - Package the AWS Lambda worker via `bash scripts/package_lambda.sh`.
  - Provision AWS (`worker-aws` Lambda + Function URL, DynamoDB, S3, SQS, budgets) and GCP (`worker-gcp` Cloud Run, `quarantine-pool` Cloud Run capped at 5 instances, Artifact Registry, GCS, Pub/Sub) with `bash scripts/deploy_live.sh`.
- **Control Plane on GCP Cloud Run**:
  - Build and deploy `services/control-plane.Dockerfile` with `--min-instances=0 --max-instances=1` so in-memory rolling telemetry and `DecisionLog` state stay consistent across dashboard requests while scaling to zero when idle.
- **Frontend on Vercel (`vercel.json`)**:
  - Serves `landing/` at `/`, `dashboard/` at `/dashboard/`, and proxies `/ops/*`, `/telemetry/*`, `/control-plane/*`, `/decisions/*`, `/state`, `/score`, `/auth/*`, `/redteam/*`, `/health`, and `/docs` to the Cloud Run control-plane backend.

---

## Security and Privacy Notes

- **Feature-only telemetry**: Raw HTTP request bodies are never stored or forwarded to scoring, agents, or decision logs.
- **No secrets in version control**: Keep all API keys, internal auth tokens, admin tokens, signing secrets, `.env*` files, and Terraform state files out of Git.
- **Least-privilege isolation**: Propose-only agent roles are separated from apply/commit roles, and live worker endpoints enforce `x-internal-auth` validation.
