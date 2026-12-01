# SpendShield Architecture

SpendShield separates **request handling (L1)** from **telemetry & state (L2)**, **bounded agent proposals (L3)**, and the **safety pipeline (L4)** so autonomous optimization never gets direct write access to cloud infrastructure.

```mermaid
flowchart LR
  C[Clients] --> GW[edge-gateway<br/>TypeScript]
  GW -->|features only| TC[telemetry-collector]
  GW --> RT[weighted router<br/>TypeScript]
  RT -->|legit| AWS[worker-aws<br/>Lambda]
  RT -->|legit / residency| GCP[worker-gcp<br/>Cloud Run]
  RT -->|suspicious| Q[quarantine-pool<br/>max_concurrency=5]
  TC --> REC[traffic-recorder]
  TC --> LS[legitimacy-scorer]
  TC --> CSM[cloud-state-monitor]
  TC --> BC[budget-controller]
  LS & CSM & BC --> AG[Agents + Arbiter]
  AG -->|structured intents| IG[invariant-gate]
  IG --> RS[replay-simulator]
  REC --> RS
  RS --> SC[commit-controller<br/>canary -> promote/rollback]
  SC --> DL[signed decision-log]
  SC -->|config update| RT
```

## Key Security Boundaries
1. **Feature-only telemetry**: `edge-gateway` strips request payloads before telemetry emission, neutralizing prompt-injection and data-leakage risks.
2. **Propose vs. Apply split**: L3 agents emit typed `Intent` JSON objects only; only L4 `commit-controller` can update `RouterConfig` after passing `invariant-gate` and `replay-simulator`.
3. **Quarantine blast-radius cap**: Suspicious traffic is diverted to `quarantine-pool` capped at `max_concurrency = 5` (and `max_instance_count = 5` in Cloud Run Terraform).
4. **Tamper-evident audit**: Every intent, gate rejection, replay outcome, and commit/rollback is hash-chained and signed in `decision-log` with an optional `WitnessMeshHook` for cross-cloud anchoring.
