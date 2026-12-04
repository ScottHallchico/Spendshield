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
   - **`TrafficAnalystAgent`**: Classifies traffic regimes (`benign`, `flash_crowd`, `dow_attack`, `mixed`) and proposes tenant throttling or quarantine threshold updates.
   - **`FinOpsAgent`**: Monitors daily budget burn and quota pressure, proposing traffic shifts, heavy endpoint degradation (`/api/report`), or top-spender throttling.
   - **`PlacementAgent`**: Compares live AWS vs. GCP `p95_ms`, error rates, and quota usage to propose bounded `15%` weight shifts.
   - **`Arbiter`**: Ranks competing proposals using weighted multi-objective utility (`availability`, `cost`, `risk`).
   - **`RedTeamSandboxAgent`**: Generates synthetic standard and stealth DoW patterns for sandbox evaluation (`POST /redteam/simulate`).
   - **`SlowPathLLMHook`** (`services/shared-py/spendshield_core/hooks.py`): Optional off-hot-path explanation interface (defaults to deterministic template summaries via `StubSlowPathLLMHook`; no LLM runs on the request hot path).

4. **5-Stage Safety Pipeline and Audit (`policies/invariants.yaml`)**
   - **Stage 1 - `InvariantGate`** (`services/invariant-gate`): Blocks unsupported actions, attempts to disable `auth`, `rate_limits`, or `logging`, weight shifts above `20%` per minute, or quarantine concurrency caps above `5`.
   - **Stage 2 - `ReplaySimulator`** (`services/replay-simulator`): Runs counterfactual simulation over recent recorded traffic to reject proposals that push load into unhealthy or saturated clouds.
   - **Stage 3 - `CommitController`** (`services/commit-controller`): Applies a `10%` canary slice over a `30s` observation window and triggers automatic rollback if availability, latency, or cost regresses.
   - **Stage 4 - `DecisionLog` and Cross-Cloud Witness Anchoring** (`services/decision-log`, `services/shared-py/spendshield_core/cloud_adapters.py`): Produces SHA-256 hash-chained, signed decision records optionally anchored to AWS S3 and GCP Cloud Storage.

---

## Evaluation Results

Summary from `experiments/results/REPORT.md` across **240 simulated runs** (10 runs x 6 scenarios x 4 baselines):

- DoW / Mixed attack cost reduction (`full_pipeline` vs. `plain_autoscaler`): **93.88%**
- `full_pipeline` average legitimate request success rate: **93.37%**
- Harmful injected actions blocked (`full_pipeline`): **100.0%** (vs. **75.0%** with `agents_gate_only`)
- Replay simulator calibration MAPE: **2.61%** cost, **3.52%** p95 latency

| Baseline | Avg Cost (USD) | DoW/Mixed Cost (USD) | Avg p95 (ms) | Legit Success | Harmful Actions Blocked |
|---|---:|---:|---:|---:|---:|
| `plain_autoscaler` | $0.00171 | $0.00343 | 453.03 ms | 90.66% | 0.0% |
| `rules_only` | $0.00057 | $0.00038 | 372.50 ms | 91.12% | 0.0% |
| `agents_gate_only` | $0.00043 | $0.00021 | 314.05 ms | 90.77% | 75.0% |
| `full_pipeline` | $0.00043 | $0.00021 | 313.77 ms | 93.37% | 100.0% |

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
