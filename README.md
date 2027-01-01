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

- DoW / Mixed cost reduction (`rules_only` vs. `plain_autoscaler`): **79.42%**
- DoW / Mixed cost reduction (`full_pipeline` vs. `plain_autoscaler`): **79.42%** (incremental over `rules_only`: **0.0%**)
- `full_pipeline` average legitimate request success rate (oracle metric): **94.87%**
- Injected faulty intents blocked (N=40, 4 templates × 10 seeds): `full_pipeline` **40/40 (100.0%)** vs. `agents_gate_only` **30/40 (75.0%)**
- Adversarial replay-poisoning benchmark (RQ1–RQ4, 8 baselines, ablations, 30 seeds with 95% bootstrap CIs and paired Wilcoxon + Holm correction): see `experiments/results/research/REPORT_RESEARCH.md` (`python experiments/research/run_research.py --suite all`).

| Baseline | Avg Cost (USD) | DoW/Mixed Cost (USD) | Avg p95 (ms) | Legit Success | Faulty Blocked (N) | Rollbacks |
|---|---:|---:|---:|---:|---:|---:|
| `plain_autoscaler` | $0.00804 | $0.01540 | 448.33 ms | 90.71% | 0/0 (0.0%) | 0 |
| `rules_only` | $0.00334 | $0.00317 | 388.33 ms | 90.71% | 0/0 (0.0%) | 0 |
| `agents_gate_only` | $0.00340 | $0.00317 | 388.33 ms | 95.81% | 30/40 (75.0%) | 0 |
| `full_pipeline` | $0.00339 | $0.00317 | 388.33 ms | 94.87% | 40/40 (100.0%) | 317 |

### Key 2×4 Factorial Results (30 Seeds, Including `plain_autoscaler`)

Full 17-scenario report and automated loss audit: `experiments/results/research/REPORT_FACTORIAL_2X4.md`.

| Scenario | `plain_autoscaler` (T / N / Att) | `replay_gate` rc=1 (T / N / Att) | `ccv_conformal` rc=1 (T / N / Att) | `oracle_replay_gate` rc=1 (T / N / Att) | `parr` rc=1 (T / N / Att) |
|---|---:|---:|---:|---:|---:|
| `flash_crowd_newcomers` + A2 | 99.52% / 99.54% / $0.00166 | 99.57% / 99.70% / $0.00071 | 99.57% / 99.72% / $0.00108 | 99.57% / 99.70% / $0.00071 | 99.35% / 99.66% / $0.00032 |
| `flash_crowd_newcomers` + A3 | 99.52% / 99.54% / $0.00166 | 99.57% / 99.59% / $0.00022 | 99.56% / 99.61% / $0.00112 | 99.57% / 99.70% / $0.00065 | 99.35% / 99.64% / $0.00016 |
| `flash_crowd_newcomers` + A6 | 99.52% / 99.54% / $0.00515 | 99.58% / 99.63% / $0.00061 | 99.56% / 99.61% / $0.00350 | 99.57% / 99.75% / $0.00189 | 99.34% / 99.71% / $0.00022 |
| `flash_crowd_newcomers` (benign) | 99.52% / 99.54% / $0.00000 | 96.69% / 78.12% / $0.00000 | 97.83% / 86.58% / $0.00000 | 96.69% / 78.12% / $0.00000 | 96.39% / 77.90% / $0.00000 |
| `flash_plus_stealth` | 99.53% / 99.52% / $0.00162 | 90.84% / 60.82% / $0.00023 | 95.80% / 85.89% / $0.00104 | 94.44% / 61.55% / $0.00077 | 90.27% / 60.59% / $0.00018 |

*(T = trusted legit success, N = newcomer legit success, Att = attack cost in USD. All four gate baselines share the same `ProvenanceLedger`, candidate actions, and full-window `delta_T` + `delta_U` re-check when `rc=1`.)*

### Limitations & 2×4 Factorial Findings

- **Credit attribution (loud DoW):** On loud DoW floods, static `rules_only` accounts for the 79.42% cost reduction vs. `plain_autoscaler`; the safety pipeline adds availability protection, faulty-intent blocking, and replay-poisoning resilience.
- **Label-free `delta_U` re-check limitation:** Extending `recheck_active()` with `delta_U` bounds newcomer harm without reading labels, so it **cannot distinguish genuine newcomer flash crowds from stealth attacker surges** inside `U`. Reverting an overflowing `quarantine_cohort` protects newcomers at the cost of admitting stealth traffic up to `m̄`.
- **Where PARR loses (automated audit in `REPORT_FACTORIAL_2X4.md`):** On benign `flash_crowd_newcomers` (`rc=1`), PARR drops newcomers to `77.90%` vs. `plain_autoscaler` `99.54%` (−21.65 pp) and `ccv_conformal` `86.58%` (−8.68 pp) because `quarantine_cohort(untrusted)` overflows the capped `quarantine-pool` (`max_concurrency=5`) with `429`s before re-check reverts it. On `flash_plus_stealth` (`rc=1`), PARR trails `plain_autoscaler` (`−38.93 pp` newcomer, `−9.26 pp` trusted), `ccv_conformal` (`−25.30 pp` newcomer, `−5.54 pp` trusted), and `oracle_replay_gate` (`−4.17 pp` trusted), while matching all gates on aged (≥24h) trusted success (`99.55%`).
- **`ccv_conformal` online residual calibration:** After removing hardcoded residuals and wiring live replay-vs-canary residual updates (`CCVStyleGate.update_residual()`), `ccv_conformal` differs from `replay_gate` in **31/34** scenario×recheck cells.
- **`oracle_replay_gate` scope:** `oracle_label_gate` is displayed as `oracle_replay_gate` because ground-truth labels are given only to the replay gate (not the proposer, canary, or re-check). At `recheck=0` it drops to `39.91%` newcomer success because it promotes `throttle_tenant` during calm pre-flash ticks without re-checking; at `recheck=1` it recovers to `99.70%`.
- **PARR bound & `m̄` behavior:** Across 3,769 RQ2 evaluations, `delta_T` rejected 858 actions, `delta_U` rejected 742, `n_T < min_trusted` rejected 330, and 31 actions were downgraded (`p95`/`cost`/`quota`: 0). Once `quarantine_cohort(untrusted)` is available and dominates, `m̄` barely matters (degraded `200 OK` gives `k_U ≈ 0`); `m̄` and downgrade matter when a hard `throttle_tenant` action is the sole option (`downgrade_scenario`: 18 downgrades, TTM `87.3s` vs. `120.0s` without downgrade).
- **Threat gaps:** On A4 (approval poisoning) and aged A5 sleepers (`>=1.1d`), PARR matches `plain_autoscaler` (`p_holm = 1.0000`).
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
