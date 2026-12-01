# SpendShield — Project Blueprint

**A threat-aware multi-cloud serverless control plane with a bounded-autonomy agent layer**

Course: Cloud Security (CSE-CY, RVCE) — Part B open-ended mini project
Goals: syllabus-aligned, resume-worthy, microservices and system-design heavy, deployable within a tightly controlled cloud budget, and structured around a patentable inventive concept.

> Note on novelty: nothing here is guaranteed to be novel or patentable. Related prior art exists (see Section 14). The plan is built so the core claim is narrow, measurable and testable, and so a prior-art search and a patent agent can evaluate it.

---

## 1. Problem statement

Serverless autoscaling reacts to **load**, not to **who is generating the load**. This creates a cloud-computing problem with a security flavour:

- **Denial of Wallet (DoW) / Economic DoS (EDoS):** an attacker sends junk or abusive traffic so the platform scales out, consuming cloud quota or money. The service stays "up", but the bill or the quota is the damage.
- A plain autoscaler cannot tell a **genuine flash crowd** from an attack, so it either scales for both (cost blow-up) or throttles both (loses real users).
- Multi-cloud setups make it worse: each cloud's quota and price state differs, and nothing coordinates admission, routing and budget across them.
- Adding autonomous (agentic) operations helps, but unconstrained agents can themselves take harmful actions (scale everything out during an attack, move all traffic to a cloud that is near its quota).

## 2. Core idea

A control plane that decides **admit / throttle / degrade / reroute / quarantine** from three signals jointly:

1. **Legitimacy score** of the traffic,
2. **Remaining budget / service quota** per cloud and per tenant,
3. **Live state of each cloud** (latency, error rate, quota burn, cold starts).

On top, a **multi-agent layer** proposes actions, but agents never touch cloud APIs directly. Every proposed action passes through a fixed safety pipeline:

1. Deterministic **invariant gate** (hard rules agents cannot override),
2. **Counterfactual replay** of recent traffic against the proposed action in a calibrated simulator,
3. **Staged commit** to a small traffic slice with live monitoring,
4. **Automatic rollback** if cost or availability worsens,
5. **Signed decision log** for audit.

### Candidate inventive concept (for the patent track)

> Pre-commit counterfactual replay of agent-proposed scaling and routing actions, gated by budget and security invariants, across two or more cloud providers, with a capped quarantine pool for traffic scored as suspicious, and automatic staged rollback.

Technical effect (measurable): bounded cost and preserved legitimate-request availability under attack, plus a measurable fraction of harmful agent actions blocked before they reach production.

## 3. Goals and non-goals

**Goals**
- Demonstrate the core claim with measured results (cost inflation avoided, legitimate success rate, harmful actions blocked).
- Run cost-efficiently across two clouds (AWS + GCP) within a strict budget.
- Cover every unit of the Cloud Security syllabus and all Part B requirements.
- Produce evidence suitable for an invention disclosure and an IEEE-style paper.

**Non-goals**
- Not a production-grade WAF or CDN replacement.
- Not an LLM-in-the-hot-path system (too slow and cost-heavy for a budget-constrained deployment).
- Not a general-purpose AIOps platform. The claim stays narrow.

---

## 4. Full architecture

### 4.1 Layered view

```
                         ┌──────────────────────────────┐
   Clients ───────────►  │ L1  EDGE / DATA PLANE        │
                         │  edge-gateway (auth, limits) │
                         │  weighted router             │
                         │  quarantine pool (capped)    │
                         └──────┬───────────────┬───────┘
                                │               │
                        ┌───────▼──────┐ ┌──────▼───────┐
                        │ AWS workers  │ │ GCP workers  │
                        │ Lambda +     │ │ Cloud Run    │
                        │ API Gateway  │ │              │
                        └───────┬──────┘ └──────┬───────┘
                                │ telemetry     │
                         ┌──────▼───────────────▼───────┐
                         │ L2  TELEMETRY & STATE        │
                         │  telemetry-collector         │
                         │  traffic-recorder (features) │
                         │  cloud-state-monitor         │
                         │  budget-controller           │
                         │  legitimacy-scorer           │
                         └──────────────┬───────────────┘
                                        │
                         ┌──────────────▼───────────────┐
                         │ L3  AGENT LAYER (proposals)  │
                         │  traffic-analyst agent       │
                         │  FinOps agent                │
                         │  placement agent             │
                         │  red-team agent (sandbox)    │
                         │  arbiter (utility ranking)   │
                         └──────────────┬───────────────┘
                                        │ structured intents
                         ┌──────────────▼───────────────┐
                         │ L4  SAFETY PIPELINE          │
                         │  1 invariant gate            │
                         │  2 replay simulator          │
                         │  3 staged-commit controller  │
                         │  4 rollback controller       │
                         │  5 signed decision log       │
                         └──────────────┬───────────────┘
                                        │ config changes (weights, caps, quotas)
                                        ▼
                                 back to L1 router

   Cross-cutting: IaC + CI/CD, IAM, KMS/secrets, logging/monitoring, dashboard,
   optional tamper-evident audit layer (Section 4.5)
```

### 4.2 Mermaid diagram

```mermaid
flowchart LR
  C[Clients] --> GW[edge-gateway<br/>auth + rate limits]
  GW --> RT[weighted router]
  RT -->|legit| AWS[AWS Lambda workers]
  RT -->|legit| GCP[GCP Cloud Run workers]
  RT -->|suspicious| Q[quarantine pool<br/>capped, degraded]
  AWS --> TC[telemetry-collector]
  GCP --> TC
  Q --> TC
  TC --> REC[traffic-recorder]
  TC --> LS[legitimacy-scorer]
  TC --> CSM[cloud-state-monitor]
  TC --> BC[budget-controller]
  LS --> AG
  CSM --> AG
  BC --> AG
  subgraph AG[Agent layer]
    TA[traffic analyst]
    FA[FinOps agent]
    PA[placement agent]
    RA[red-team agent]
    ARB[arbiter]
  end
  AG -->|structured intents| IG[invariant gate]
  IG --> RS[replay simulator]
  REC --> RS
  RS --> SC[staged commit]
  SC --> RB[rollback controller]
  SC --> DL[signed decision log]
  SC -->|config update| RT
```

### 4.3 Microservices catalogue

| # | Service | Responsibility | Cloud / runtime (serverless, cost-efficient) |
|---|---|---|---|
| 1 | **edge-gateway** | TLS termination, JWT/API-key auth, basic per-key rate limits, request feature extraction | API Gateway + Lambda (AWS), Cloud Run (GCP) |
| 2 | **router** | Weighted routing across clouds, quarantine diversion, reads weights from config store | Lambda / Cloud Run |
| 3 | **worker-aws / worker-gcp** | The sample protected application (2-3 endpoints with different cost profiles) | Lambda, Cloud Run |
| 4 | **quarantine-pool** | Hard-capped concurrency; serves cached or degraded responses to suspicious traffic | Cloud Run (max-instances capped) |
| 5 | **telemetry-collector** | Ingests request features and platform metrics from both clouds | Pub/Sub, SQS/SNS |
| 6 | **traffic-recorder** | Rolling buffer of the last N minutes of request **features** (never raw payloads) | DynamoDB / Firestore with TTL |
| 7 | **legitimacy-scorer** | Rule features + lightweight anomaly model (e.g. isolation forest); emits score + evidence | Lambda / Cloud Run |
| 8 | **cloud-state-monitor** | Latency, errors, cold starts, quota burn per cloud | CloudWatch / Cloud Monitoring APIs |
| 9 | **budget-controller** | Per-tenant and per-cloud cost and service-quota accounting; burn-rate forecast | Lambda + datastore |
| 10 | **agent-traffic-analyst** | Hypothesis: flash crowd vs DoW, with confidence and evidence | Lambda / Cloud Run |
| 11 | **agent-finops** | Forecasts burn, proposes throttling / rerouting | same |
| 12 | **agent-placement** | Proposes cross-cloud load shifts | same |
| 13 | **agent-redteam** | Sandbox-only: generates synthetic surge/attack patterns, tunes thresholds by adversarial self-play | local / scheduled job |
| 14 | **arbiter** | Ranks competing intents by a multi-objective utility (availability, cost, risk) | Lambda / Cloud Run |
| 15 | **invariant-gate** | Deterministic policy engine; rejects intents violating hard rules | Lambda / Cloud Run |
| 16 | **replay-simulator** | Replays recorded traffic features against a calibrated platform model under a proposed action; predicts cost, p95 latency, legitimate success | Cloud Run job / Lambda |
| 17 | **commit-controller** | Applies an approved action to a small traffic slice, watches live metrics, promotes or triggers rollback | Lambda / Cloud Run |
| 18 | **decision-log** | Append-only, signed record of every intent, gate result, replay result and outcome | S3 / GCS + KMS signing |
| 19 | **dashboard** | Real-time view of cost, latency, decisions, agent proposals, blocked actions | static site + API |
| 20 | **load-lab** | k6/Locust scenarios and the faulty-agent injector (test harness) | local / CI |

### 4.4 Control flow

**Data plane (per request)**
1. Client calls `edge-gateway`: authenticate, extract features, apply basic limits.
2. `router` consults current weights and the legitimacy score and sends the request to AWS workers, GCP workers, or the quarantine pool.
3. Workers respond; telemetry (features and metrics, no payload text) goes to the `telemetry-collector`.

**Control plane (every few seconds)**
1. Scorer, state monitor and budget controller update the situation picture.
2. Agents each emit **structured intents** (never direct API calls).
3. `arbiter` ranks the intents.
4. Top intent goes through: invariant gate, replay simulation, staged commit, monitoring, then promote or rollback.
5. Everything is written to the signed `decision-log`.

### 4.5 Optional module: tamper-evident audit layer (WitnessMesh)

An extension that fits Unit IV and V and strengthens the "security layer" story:
- Normalise audit events from CloudTrail and GCP Audit Logs.
- Hash-chain them into Merkle checkpoints signed with each cloud's KMS key.
- Cross-anchor each cloud's checkpoint into the other cloud's storage, so neither cloud's admin can silently rewrite history.
- The `decision-log` becomes a first-class consumer: agent decisions are anchored too.
- Produce an offline-verifiable evidence bundle for incident forensics.

---

## 5. Agent layer in detail

### 5.1 Agents

| Agent | Input | Output | Notes |
|---|---|---|---|
| Traffic analyst | features, scorer output | classification (flash crowd / DoW / benign) + confidence + evidence | fast path uses rules/light model; LLM only for explanation |
| FinOps | budget-controller, cloud prices, quota | throttle / reroute / degrade proposals with predicted cost delta | forecasts quota exhaustion time |
| Placement | cloud-state-monitor | weight-shift proposals across AWS/GCP | respects data-residency tags |
| Red-team (sandbox) | simulator | synthetic attack/surge patterns; threshold tuning | never runs against production routing |
| Arbiter | all intents | ranked intent list | utility = w1·availability − w2·cost − w3·risk |

### 5.2 Intent schema (example)

```json
{
  "intent_id": "uuid",
  "agent": "finops",
  "action": "shift_weight",
  "params": { "tenant": "tenant-x", "from": "aws", "to": "gcp", "percent": 30 },
  "predicted": { "cost_delta_usd": -1.2, "p95_ms_delta": 15, "legit_success_delta": 0.0 },
  "risk": "low",
  "evidence": ["aws_quota_burn_rate>0.8", "score_dist_shift"],
  "ttl_seconds": 120
}
```

### 5.3 Invariant gate (example policy)

```yaml
invariants:
  spend:
    max_daily_usd_per_cloud: 2.00
    max_projected_overrun_pct: 0
  availability:
    min_legit_success_rate: 0.95
  safety:
    never_disable: [auth, rate_limits, logging]
    max_weight_change_per_minute_pct: 20
    quota_floor_pct_per_cloud: 10
  quarantine:
    max_concurrency: 5
```

Any intent violating an invariant is rejected before simulation, and the rejection is logged.

### 5.4 Counterfactual replay simulator

- **Input:** last N minutes of recorded request features, the proposed action, current cloud state.
- **Platform model:** per-endpoint execution time, cold-start probability, concurrency limits, per-request cost (using real pricing formulas), quota consumption.
- **Output:** predicted cost, p95 latency and legitimate-request success under the proposed action versus the status quo.
- **Calibration:** run small real tests at modest load, compare predicted vs actual, and report the prediction error (e.g. MAPE). That number is the key evidence that the replay is a technical mechanism and not a guess.

### 5.5 Staged commit and rollback

1. Apply the action to a small slice (e.g. 5-10% of traffic).
2. Watch live cost rate, success rate and latency against thresholds for a short window.
3. If healthy, widen to 100%; if any metric degrades beyond tolerance, roll back automatically and log the reason.

### 5.6 Where LLMs are (and aren't) used

- **Fast path (per request / per cycle):** rules and lightweight models only.
- **Slow path:** incident reasoning, human-readable explanations of decisions, turning natural-language policy into invariants. Use a low-cost hosted LLM API (check current limits and pricing) or a small local model.
- **Prompt-injection defence:** request payloads are untrusted. Agents receive only extracted numeric/categorical features, never raw payload text.

---

## 6. Security layers (multi-layer, per Part B)

| Layer | Controls |
|---|---|
| **IAM** | Least-privilege roles per service; cross-cloud access via OIDC workload identity federation (no long-lived keys); separate roles for agents (propose only) and commit-controller (apply only) |
| **Network segmentation** | Private service-to-service paths where cost allows; quarantine pool isolated; avoid NAT gateways (cost) |
| **Encryption** | TLS in transit; encryption at rest for stores and logs; KMS-backed signing keys for the decision log |
| **Secrets** | Secrets Manager / Secret Manager, no secrets in repo |
| **Application / API** | JWT/API-key auth, request validation, WAF-style rules, throttling |
| **Monitoring and detection** | CloudWatch / Cloud Monitoring, alerting on budget burn and anomaly spikes |
| **Incident response** | Automated detection to gated response; simulated incident and recovery drills |
| **Supply chain / CI/CD** | GitHub Actions with OIDC, IaC scanning (Checkov/tfsec), container/dependency scanning (Trivy), SBOM |
| **AI-specific** | Feature-only agent inputs, bounded action space, invariant gate, signed decisions |

### Threat model (STRIDE sketch)

| Threat | Example | Mitigation |
|---|---|---|
| Spoofing | Forged API keys / tokens | JWT validation, key rotation, token reputation in scorer |
| Tampering | Altering agent decisions or logs | Signed decision log, optional cross-cloud anchoring |
| Repudiation | Disputing who changed routing | Signed, append-only log with agent identity |
| Information disclosure | Payload leakage into agents/logs | Feature-only telemetry, encryption, least-privilege reads |
| Denial of service / wallet | Flood causing cost blow-up | Legitimacy scoring, quarantine pool, spend invariants |
| Elevation of privilege | Compromised agent calling cloud APIs | Agents emit intents only; separate apply-only role; gate |
| Prompt injection | Malicious request text steering an LLM | No raw payloads to agents, LLM off the hot path |
| Misconfiguration | Public buckets, over-broad IAM | IaC scanning, Prowler/ScoutSuite audits |

---

## 7. Syllabus alignment

| Syllabus | How the project covers it |
|---|---|
| **Unit I**: concepts, service/deployment models, shared responsibility, threat landscape | Serverless + multi-cloud design; shared-responsibility analysis per component; DoW/EDoS and AI-agent threats in the threat model |
| **Unit II**: platform/infrastructure/data security, VPC, storage encryption, KMS | Private networking, encrypted stores, KMS signing, secrets management across AWS and GCP |
| **Unit III**: secure SDLC, API security, CI/CD, IAM, WAF/Shield | Secure pipeline, API gateway protection, OIDC-federated IAM, WAF-style rules |
| **Unit IV**: SecOps, logging/monitoring, SOAR, forensics | Telemetry, detection, automated gated response, signed decision log, forensics-ready evidence |
| **Unit V**: risk/governance, compliance, BCP/DR, pen testing | Risk register, compliance mapping (Section 9), cross-cloud failover as DR, pen test on own deployment |

| Lab (Part A) | Project component |
|---|---|
| 1. Secure deployment with IAM and networking | Terraform baseline, least-privilege roles, OIDC federation |
| 2. Data encryption in cloud storage | Encrypted stores, KMS keys |
| 3. Monitoring and logging | Telemetry pipeline, dashboards, alerts |
| 4. Secure app deployment and API gateway protection | edge-gateway, throttling, auth |
| 5. Incident detection and response simulation | DoW scenarios, gated automated response |
| 6. Backup and disaster recovery | Cross-cloud failover drill, config/log backups |
| 7. Penetration testing on cloud resources | CloudGoat/Pacu-style testing and Prowler/ScoutSuite audit of your own deployment |

**Part B checklist:** two clouds (AWS + GCP), basic infrastructure (app + datastore + backup), multi-layer security (IAM, segmentation, encryption, monitoring), incident detection and simulated recovery, architecture diagram, and a brief report covering threat modelling, security tools used and compliance considerations.

**Course outcomes:** CO1 (principles and challenges), CO2 (secure infra/apps/data across clouds), CO3 (monitoring, IR, forensics), CO4 (governance, compliance, BCP/DR).

---

## 8. Tech stack and cost-controlled deployment

**Stack:** Terraform (IaC), GitHub Actions (CI/CD, OIDC), Python or Node for services, DynamoDB + Firestore, SQS/SNS + Pub/Sub, S3 + GCS, KMS on both clouds, k6/Locust for load tests, a static dashboard.

**Initial deployment budget and quota notes (verify at signup, terms change):**
- **AWS:** new accounts choose a Free or Paid plan. The Free plan gives up to about $200 in credits for up to 6 months and closes automatically when the time or credits run out; it is for new customers only. Some account actions (e.g. joining AWS Organizations) convert it to Paid. Check that the services you need (Lambda, API Gateway, DynamoDB, SQS/SNS, KMS, CloudTrail, CloudWatch) are available on your plan, and keep everything in Terraform so you can redeploy.
- **GCP:** Always Free tier covers items like Cloud Run, Pub/Sub, Firestore and Secret Manager within limits; a billing account is required.
- **Azure (optional third cloud):** Azure for Students offers credits via college email.
- **Cost traps:** NAT gateways, idle load balancers, always-on VMs, high-volume logging. Use serverless, set budget alerts on day one, and run large-scale scenarios in the simulator rather than against live endpoints.
- Check each provider's policy on load-testing your own resources.

---

## 9. Compliance considerations (for the report)

- **ISO/IEC 27001:2022:** logging and monitoring controls (Annex A 8.15 / 8.16), access control, cryptography.
- **GDPR:** Art. 32 (security of processing), data minimisation (features, not payloads).
- **HIPAA:** audit controls (§164.312(b)) as an example mapping if the sample app were health-related.
- **India DPDP Act 2023:** data minimisation, purpose limitation, security safeguards.
- Data-residency tags on workloads, honoured by the placement agent.

---

## 10. Data model (sketch)

- `request_features`: ts, tenant, endpoint, token_age, payload_size_bucket, rate_bucket, score, route (TTL: a few hours)
- `cloud_state`: ts, cloud, p95_ms, error_rate, cold_start_rate, quota_used_pct
- `budget`: tenant/cloud, period, spend_usd, quota_used, forecast_exhaustion_ts
- `intents`: id, agent, action, params, predicted, risk, status
- `decisions`: intent_id, gate_result, replay_result, commit_stage, outcome, signature
- `config`: router weights, quarantine caps, policy version

---

## 11. Evaluation plan

**Baselines**
1. Plain autoscaler
2. Rules only (legitimacy score + static thresholds)
3. Agents without replay (gate only)
4. Full pipeline (gate + replay + staged commit + rollback)

**Scenarios (at least 10 runs each):** normal load, genuine flash crowd, denial-of-wallet, mixed (flash crowd + attack), one cloud near quota exhaustion, and **faulty-agent injection** (deliberately harmful intents).

**Metrics:** cost inflation avoided, service quota consumed, legitimate-request success rate, p95 latency, time to detect, harmful actions blocked (by gate / by replay / by rollback), replay prediction error (calibration), decision overhead per cycle, total cost of running the platform (target: minimal).

**Ablations:** with/without replay, with/without staged commit, one cloud vs two, rules vs model scorer.

**Red-team self-play (stretch):** the red-team agent generates harder attack patterns in the simulator; report how thresholds adapt and whether results hold on a held-out attack set.

---

## 12. Repository structure

```
spendshield/
├── infra/                # Terraform: aws/, gcp/, shared/
├── services/
│   ├── edge-gateway/
│   ├── router/
│   ├── worker-aws/
│   ├── worker-gcp/
│   ├── quarantine-pool/
│   ├── telemetry-collector/
│   ├── traffic-recorder/
│   ├── legitimacy-scorer/
│   ├── cloud-state-monitor/
│   ├── budget-controller/
│   ├── agents/           # traffic-analyst, finops, placement, redteam, arbiter
│   ├── invariant-gate/
│   ├── replay-simulator/
│   ├── commit-controller/
│   └── decision-log/
├── dashboard/
├── load-lab/             # k6/Locust scenarios, faulty-agent injector
├── policies/             # invariants.yaml
├── docs/                 # architecture, threat model, invention-disclosure drafts
├── experiments/          # raw data, notebooks, plots
└── .github/workflows/    # CI/CD with OIDC, IaC and image scanning
```

Keep the repo **private** until a provisional patent application is filed.

---

## 13. Phased roadmap

**Phase 0 — Proof of concept of the core claim (about 4 weeks)**
- Wk 1: Terraform baseline, sample app on Lambda + Cloud Run, router, cost model.
- Wk 2: traffic-recorder, replay simulator, calibration against small real runs.
- Wk 3: invariant gate, two agents (traffic analyst + FinOps), staged commit and rollback, signed log.
- Wk 4: experiments (all four baselines, faulty-agent injection), plots, architecture diagram, threat model, draft invention disclosure.

**Phase 1 — Full architecture (about 3-4 more weeks)**
- Placement agent, arbiter utility tuning, quarantine pool refinements, full dashboard, CI/CD hardening, pen test and compliance mapping, DR drill.

**Phase 2 — Extensions**
- Red-team self-play, WitnessMesh audit layer with cross-cloud anchoring, third cloud (Azure) or Kubernetes variant, multi-tenant budgets, LLM-based explanation and policy-to-invariant translation.

---

## 14. Patent and publication strategy

**Reality check:** adding "AI" or "agents" does not make an invention patentable. What matters is a specific technical mechanism, a measurable technical effect, novelty and non-obviousness.

**Prior art to search (keywords):** economic denial of sustainability / EDoS mitigation; denial of wallet serverless; autonomous cloud remediation; simulation before deploy of autoscaling policy; multi-cloud serverless routing; AIOps safe action validation; cloud cost-aware admission control. Sources: Google Patents, Espacenet, India's InPASS, IEEE Xplore, arXiv. Related known art includes EDoS research literature, cloud vendors' DDoS and cost-protection services, WAF rate limiting, multi-cloud brokers and schedulers.

**Keep the claim narrow:** the combination of (a) legitimacy-aware admission, (b) cross-cloud quota/budget state, (c) pre-commit counterfactual replay of agent-proposed actions, (d) invariant gating, (e) capped quarantine pool and staged rollback.

**Variants to document (for broader claims later):** three or more clouds; Kubernetes instead of serverless; different legitimacy signals; different invariants; replay via learned model vs analytic model; edge/CDN placement.

**Practical steps**
1. Keep a dated lab notebook and a private git history; save raw data and plots.
2. Do a prior-art search and record what you found and how your claim differs.
3. Talk to a registered patent agent or RVCE's IP cell (also ask about filing support).
4. **File a provisional application before any public disclosure** (public repo, LinkedIn post, paper, demo talk).
5. India: software-related claims face Section 3(k) ("computer programme per se"), so frame the claim around the technical effect on resource control, not the algorithm alone.
6. After filing, publish: a paper with benchmark numbers is a strong outcome even if the patent does not proceed.

---

## 15. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Promotional credits exhausted or account closes | Terraform everything, budget alerts, simulator for large scenarios |
| Replay model inaccurate | Calibrate against real runs; report error; widen safety margins in the gate |
| Agent proposes harmful action | Invariant gate, replay, staged commit, rollback, signed log |
| LLM latency/quota | Keep LLM off the hot path |
| Prompt injection | Feature-only agent inputs |
| Scope creep | Phase 0 proves one claim first |
| Prior art overlaps the claim | Early search; adjust claim toward the specific combination |
| Premature disclosure harms patent | Private repo, file provisional before publishing |

---

## 16. Deliverables checklist

- [ ] Working deployment on AWS + GCP (Terraform-reproducible)
- [ ] Replay simulator with calibration report
- [ ] Invariant policy file and gate
- [ ] Agents emitting structured intents; arbiter
- [ ] Staged commit, rollback and signed decision log
- [ ] Experiment data, plots and ablations
- [ ] Architecture diagram (security architecture)
- [ ] Threat model (STRIDE table)
- [ ] Security tools report (Prowler/ScoutSuite/Checkov/Trivy/CloudGoat or Pacu)
- [ ] Compliance mapping
- [ ] DR / incident simulation write-up
- [ ] Invention disclosure draft (problem, prior art, claims, embodiments, figures)
- [ ] Paper draft (optional but recommended)

---

## 17. Resume bullets (fill in the measured values)

- Built **SpendShield**, a multi-cloud (AWS + GCP) serverless control plane with threat-aware autoscaling that cut attack-induced cost by **X%** while preserving **Y%** of legitimate traffic.
- Designed a bounded-autonomy agent layer in which every agent action passes an invariant gate and **counterfactual traffic replay** before staged commit, blocking **Z%** of injected harmful actions.
- Delivered 15+ microservices with Terraform IaC, OIDC-federated CI/CD, KMS-signed decision logs and STRIDE threat modelling.

---

## 18. Open assumptions to confirm

- Second cloud: GCP (default) or Azure.
- Implementation language(s) for services.
- Whether to include the WitnessMesh audit layer in the course submission or keep it as an extension.
- Which LLM option (hosted API vs small local model) for the slow path.
- Team size and who owns which services.
