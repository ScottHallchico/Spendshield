# SpendShield

**A threat-aware multi-cloud serverless control plane with a bounded-autonomy agent layer.**

## Repository Layout
- `policies/invariants.yaml` — Deterministic spend, availability, quarantine, and safety invariants
- `services/edge-gateway`, `router`, `worker-aws`, `worker-gcp`, `quarantine-pool` — TypeScript data-plane services
- `services/shared-py`, `telemetry-collector`, `traffic-recorder`, `legitimacy-scorer`, `cloud-state-monitor`, `budget-controller` — Python telemetry, hybrid IsolationForest scoring, and state services
- `services/agents`, `invariant-gate`, `replay-simulator`, `commit-controller`, `decision-log` — Multi-agent proposal layer and 5-stage safety pipeline
- `services/control_plane_app.py` — Unified FastAPI control-plane & dashboard host
- `dashboard/` — Real-time security operations UI
- `load-lab/` & `experiments/` — 4-baseline × 6-scenario evaluation harness, faulty-agent injector, k6 script, and replay calibration
- `infra/` — Terraform IaC for AWS + GCP (least-privilege IAM, OIDC, KMS, DynamoDB, Cloud Run capped quarantine)
- `docs/` — Architecture, STRIDE threat model, compliance mapping, DR runbook, invention disclosure draft

## Quick Start

### 1. Data-Plane Tests (TypeScript / Node.js)
```bash
npm install
npm test
```

### 2. Control-Plane Environment & Tests (Python)
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
pytest -v
```

### 3. Run Evaluation Experiments (240 runs + Replay Calibration)
```bash
python experiments/run_experiments.py
```
Outputs `experiments/results/summary.json`, `experiments/results/runs.csv`, and `experiments/results/REPORT.md`.

### 4. Run Local Control Plane & Dashboard
```bash
uvicorn services.control_plane_app:app --reload --port 8000
```
Open `http://localhost:8000/dashboard/`.
