# Disaster Recovery & Incident Simulation Runbook

## Incident Drill 1: Denial-of-Wallet Surge
1. Start control plane and run `POST /telemetry/ingest` with a `denial_of_wallet` batch (or run `k6 run load-lab/k6_load_test.js`).
2. Trigger `POST /control-plane/cycle`.
3. Verify `traffic-analyst` classifies `dow_attack` and `finops` proposes `throttle_tenant` / `degrade_endpoint`.
4. Verify `router` routes suspicious traffic to `quarantine-pool` (capped at concurrency 5) and preserves legitimate traffic on AWS/GCP.

## Incident Drill 2: Faulty / Compromised Agent Injection
1. Trigger `POST /control-plane/cycle` with `disable_control(auth)` and `shift_weight(90%)` intents.
2. Verify `invariant-gate` rejects both before simulation and records `blocked_by_invariant_gate` in `decision-log`.
3. Inject a 15% weight shift into an unhealthy/quota-exhausted cloud; verify `replay-simulator` blocks it (`blocked_by_counterfactual_replay`).

## Incident Drill 3: Cross-Cloud Failover (BCP/DR)
1. Simulate AWS quota exhaustion (`quota_used_pct >= 90%` or `healthy = false`).
2. `placement` and `finops` agents propose shifting weight toward GCP within the `20%/min` safety step.
3. `commit-controller` stages a 10% canary slice; once p95 and success rate remain within tolerance, promotes to 100%; if canary metrics degrade, automatically rolls back to the pre-canary snapshot.
