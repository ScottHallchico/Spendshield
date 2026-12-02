#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TF_DIR="$ROOT_DIR/infra/envs/live"
ENV_FILE="$ROOT_DIR/.env.live"

AWS_REGION="${AWS_REGION:-ap-southeast-2}"
GCP_PROJECT_ID="${GCP_PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || echo 'spendshield-dev-project')}"
GCP_REGION="${GCP_REGION:-us-central1}"
ENVIRONMENT="${ENVIRONMENT:-dev}"

# Bridge `aws login` session credentials for Terraform AWS provider
if [[ -z "${AWS_ACCESS_KEY_ID:-}" ]]; then
  eval "$(AWS_REGION="$AWS_REGION" aws configure export-credentials --format env)"
fi

# Generate stable tokens if not already set in .env.live or env
if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

SPENDSHIELD_INTERNAL_TOKEN="${SPENDSHIELD_INTERNAL_TOKEN:-$(python3 -c 'import secrets; print(secrets.token_hex(24))')}"
SPENDSHIELD_ADMIN_TOKEN="${SPENDSHIELD_ADMIN_TOKEN:-$(python3 -c 'import secrets; print(secrets.token_hex(24))')}"
SPENDSHIELD_SIGNING_SECRET="${SPENDSHIELD_SIGNING_SECRET:-$(python3 -c 'import secrets; print(secrets.token_hex(32))')}"

echo "[1/5] Packaging worker-aws Lambda..."
bash "$ROOT_DIR/scripts/package_lambda.sh"

echo "[2/5] Bootstrapping GCP APIs & Artifact Registry via Terraform..."
terraform -chdir="$TF_DIR" init -input=false
terraform -chdir="$TF_DIR" apply -auto-approve -input=false \
  -target="module.gcp.google_project_service.apis" \
  -target="module.gcp.google_artifact_registry_repository.spendshield" \
  -var="aws_region=$AWS_REGION" \
  -var="gcp_project_id=$GCP_PROJECT_ID" \
  -var="gcp_region=$GCP_REGION" \
  -var="environment=$ENVIRONMENT" \
  -var="internal_auth_token=$SPENDSHIELD_INTERNAL_TOKEN"

AR_REPO="$(terraform -chdir="$TF_DIR" output -raw gcp_artifact_registry_repo)"
WORKER_GCP_IMAGE="$AR_REPO/worker-gcp:latest"
QUARANTINE_IMAGE="$AR_REPO/quarantine-pool:latest"

echo "[3/5] Building & pushing Cloud Run images to Artifact Registry..."
ACCESS_TOKEN="$(gcloud auth print-access-token 2>/dev/null || gcloud auth application-default print-access-token)"
echo "$ACCESS_TOKEN" | docker login -u oauth2accesstoken --password-stdin "https://${GCP_REGION}-docker.pkg.dev"
docker build -t "$WORKER_GCP_IMAGE" "$ROOT_DIR/services/worker-gcp"
docker push "$WORKER_GCP_IMAGE"
docker build -t "$QUARANTINE_IMAGE" "$ROOT_DIR/services/quarantine-pool"
docker push "$QUARANTINE_IMAGE"

echo "[4/5] Applying full AWS + GCP Terraform stack..."
terraform -chdir="$TF_DIR" apply -auto-approve -input=false \
  -var="aws_region=$AWS_REGION" \
  -var="gcp_project_id=$GCP_PROJECT_ID" \
  -var="gcp_region=$GCP_REGION" \
  -var="environment=$ENVIRONMENT" \
  -var="internal_auth_token=$SPENDSHIELD_INTERNAL_TOKEN" \
  -var="worker_gcp_image=$WORKER_GCP_IMAGE" \
  -var="quarantine_pool_image=$QUARANTINE_IMAGE"

echo "[5/5] Writing $ENV_FILE..."
cat > "$ENV_FILE" <<EOF
SPENDSHIELD_MODE=live
AWS_REGION=$AWS_REGION
GCP_PROJECT_ID=$GCP_PROJECT_ID
GCP_REGION=$GCP_REGION
SPENDSHIELD_INTERNAL_TOKEN=$SPENDSHIELD_INTERNAL_TOKEN
SPENDSHIELD_ADMIN_TOKEN=$SPENDSHIELD_ADMIN_TOKEN
SPENDSHIELD_SIGNING_SECRET=$SPENDSHIELD_SIGNING_SECRET
SPENDSHIELD_AUTO_CYCLE_SEC=15
CONTROL_PLANE_URL=http://localhost:8000
ROUTER_URL=http://localhost:8002
EDGE_GATEWAY_URL=http://localhost:8001
AWS_WORKER_URL=$(terraform -chdir="$TF_DIR" output -raw aws_worker_url)
AWS_WORKER_FUNCTION_NAME=$(terraform -chdir="$TF_DIR" output -raw aws_worker_function_name)
GCP_WORKER_URL=$(terraform -chdir="$TF_DIR" output -raw gcp_worker_url)
GCP_WORKER_SERVICE_NAME=$(terraform -chdir="$TF_DIR" output -raw gcp_worker_service_name)
QUARANTINE_URL=$(terraform -chdir="$TF_DIR" output -raw gcp_quarantine_url)
GCP_QUARANTINE_SERVICE_NAME=$(terraform -chdir="$TF_DIR" output -raw gcp_quarantine_service_name)
SPENDSHIELD_S3_BUCKET=$(terraform -chdir="$TF_DIR" output -raw aws_decision_log_bucket)
SPENDSHIELD_GCS_BUCKET=$(terraform -chdir="$TF_DIR" output -raw gcp_decision_log_bucket)
SPENDSHIELD_DDB_FEATURES_TABLE=$(terraform -chdir="$TF_DIR" output -raw aws_traffic_features_table)
SPENDSHIELD_DDB_TENANTS_TABLE=$(terraform -chdir="$TF_DIR" output -raw aws_tenants_table)
SPENDSHIELD_SQS_QUEUE_URL=$(terraform -chdir="$TF_DIR" output -raw aws_telemetry_queue_url)
SPENDSHIELD_PUBSUB_TOPIC=$(terraform -chdir="$TF_DIR" output -raw gcp_pubsub_topic_name)
EOF

echo "Live deployment complete. Environment saved to $ENV_FILE"
