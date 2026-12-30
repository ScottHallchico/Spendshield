# STRIDE Threat Model

| Category | Threat Example | Affected Component | Mitigation Implemented |
|---|---|---|---|
| **Spoofing** | Forged or replayed API keys / bearer tokens | `edge-gateway` | API key & JWT structural validation; `token_age_sec` penalized in `legitimacy-scorer` |
| **Tampering** | Altering agent proposals or deleting audit logs | `decision-log` | Canonical JSON SHA-256 hash chaining + HMAC/KMS signing (`verify_chain()`), optional `WitnessMeshHook` |
| **Tampering / Elevation** | Replay-window poisoning (veto or approval poisoning via attacker-crafted telemetry) | `replay-simulator`, `provenance-ledger` | PARR (`RobustReplayGate`) splits T/U via server-side `ProvenanceLedger`, enforces dual cohort bounds (`delta_T`, `delta_U`), downgrades untrusted throttles to quarantine, and calibrates `delta_U` only on trusted canary outcomes |
| **Repudiation** | Disputing which agent triggered a routing shift | `agents`, `decision-log` | Every `DecisionRecord` binds `agent`, `intent_id`, `gate_result`, `replay_result`, and signature |
| **Information Disclosure** | Sensitive payload text leaking to logs or LLM | `telemetry-collector`, `traffic-recorder` | `RequestFeature` records only size buckets, rates, and endpoint names—never raw payload bytes |
| **Denial of Service / Wallet** | High-rate EDoS flood inflating serverless bills | `worker-aws`, `worker-gcp` | `legitimacy-scorer` + `quarantine-pool` (`max_concurrency=5`) + `spend.max_daily_usd_per_cloud` invariant |
| **Elevation of Privilege** | Compromised agent calling cloud APIs directly | `agents`, `commit-controller` | Separate IAM roles (`agent_propose_only` vs `commit_controller_apply`); `invariant-gate` enforces `allowed_actions` & `never_disable` |
| **Prompt Injection** | Malicious request body steering control-plane LLM | `edge-gateway`, `hooks.py` | LLM kept off hot path; `SlowPathLLMHook` only sees `DecisionRecord` metadata |
| **Cloud Misconfiguration** | Public S3/GCS buckets or unencrypted queues | `infra/aws`, `infra/gcp` | Public access blocked, KMS encryption enforced, Checkov/tfsec/Trivy in `.github/workflows/ci-security.yml` |
