# Compliance & Governance Mapping

| Standard / Regulation | Control / Article | SpendShield Mapping |
|---|---|---|
| **ISO/IEC 27001:2022** | Annex A 8.15 (Logging) & A 8.16 (Monitoring) | Hash-chained signed `decision-log`, `telemetry-collector`, CloudWatch & Cloud Monitoring alerts |
| **ISO/IEC 27001:2022** | Annex A 8.24 (Use of Cryptography) | AWS KMS & GCP Cloud KMS key rotation, TLS in transit, encrypted S3/DynamoDB/SQS/GCS |
| **GDPR** | Art. 32 (Security of Processing) & Art. 5(1)(c) (Data Minimisation) | Feature-only telemetry (`payload_size_bucket` instead of payloads); residency tag enforcement (`eu` -> `gcp`) |
| **India DPDP Act 2023** | Data Minimisation, Purpose Limitation, Security Safeguards | No PII or request body persisted in `traffic-recorder` (15-min TTL); least-privilege IAM & OIDC |
| **HIPAA (Illustrative)** | §164.312(b) Audit Controls | Append-only verifiable decision ledger (`decisions/verify`) |
