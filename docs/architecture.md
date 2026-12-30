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
  TC --> PL[provenance-ledger<br/>server-side T/U history]
  TC --> LS[legitimacy-scorer]
  TC --> CSM[cloud-state-monitor]
  TC --> BC[budget-controller]
  LS & CSM & BC --> AG[Rule-based Agents + Arbiter]
  AG -->|structured intents| IG[invariant-gate]
  IG --> RS[PARR RobustReplayGate<br/>T/U bounds + downgrade]
  REC & PL --> RS
  RS --> SC[commit-controller<br/>two-phase 10% canary]
  SC -->|trusted canary outcomes| CAL[OnlineRiskCalibrator<br/>ACI on delta_U]
  CAL --> RS
  SC --> DL[signed decision-log<br/>with PARR bounds]
  SC -->|config + cohort_rules| RT
  PL -->|trusted hashes| RT
```

## Key Security Boundaries
1. **Feature-only telemetry**: `edge-gateway` strips request payloads before telemetry emission, neutralizing prompt-injection and data-leakage risks.
2. **Propose vs. Apply split**: L3 agents emit typed `Intent` JSON objects only; only L4 `commit-controller` can update `RouterConfig` after passing `invariant-gate` and `replay-simulator`.
3. **Quarantine blast-radius cap**: Suspicious traffic is diverted to `quarantine-pool` capped at `max_concurrency = 5` (and `max_instance_count = 5` in Cloud Run Terraform).
4. **Tamper-evident audit**: Every intent, gate rejection, PARR replay bounds (`k_T/n_T`, `k_U`, `m_bar`, `delta_T`, `delta_U`), and two-phase commit/rollback is hash-chained and signed in `decision-log` with an optional `WitnessMeshHook` for cross-cloud anchoring.
5. **Adversary-aware certification (PARR)**: `ProvenanceLedger` maintains server-side identity first-seen and success history (overwriting any client-supplied age), enabling `RobustReplayGate` to bound trusted-cohort harm independently of untrusted traffic and downgrade untrusted throttles to quarantine. `OnlineRiskCalibrator` adapts `delta_U` exclusively from trusted-cohort canary outcomes.
