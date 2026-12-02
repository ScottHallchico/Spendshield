#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TF_DIR="$ROOT_DIR/infra/envs/live"

AWS_REGION="${AWS_REGION:-ap-southeast-2}"
GCP_PROJECT_ID="${GCP_PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || echo 'spendshield-dev-project')}"
GCP_REGION="${GCP_REGION:-us-central1}"
ENVIRONMENT="${ENVIRONMENT:-dev}"

if [[ -z "${AWS_ACCESS_KEY_ID:-}" ]]; then
  eval "$(AWS_REGION="$AWS_REGION" aws configure export-credentials --format env)"
fi

bash "$ROOT_DIR/scripts/package_lambda.sh"

terraform -chdir="$TF_DIR" destroy -auto-approve -input=false \
  -var="aws_region=$AWS_REGION" \
  -var="gcp_project_id=$GCP_PROJECT_ID" \
  -var="gcp_region=$GCP_REGION" \
  -var="environment=$ENVIRONMENT"
