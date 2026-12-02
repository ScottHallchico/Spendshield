#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT_DIR/.env.live"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing $ENV_FILE. Run scripts/deploy_live.sh first." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

if [[ -z "${AWS_ACCESS_KEY_ID:-}" ]]; then
  eval "$(AWS_REGION="$AWS_REGION" aws configure export-credentials --format env)"
fi

# Ensure all TypeScript services are compiled
npm run build --prefix "$ROOT_DIR"

# Seed a live DynamoDB tenant key for smoke testing
PYTHONPATH="$ROOT_DIR/services/shared-py" "$ROOT_DIR/.venv/bin/python" - <<'PY'
import os, time
from spendshield_core.cloud_adapters import DynamoDBTenantStore
store = DynamoDBTenantStore(os.environ["SPENDSHIELD_DDB_TENANTS_TABLE"], os.environ["AWS_REGION"])
store.seed_key("sk-tenant-live-1", "tenant-live", created_at_ms=int(time.time() * 1000) - 86_400_000 * 30)
print("Seeded DynamoDB tenant key: sk-tenant-live-1 -> tenant-live")
PY

echo "Starting SpendShield live hybrid control-plane + router + edge-gateway..."
echo "Dashboard URL: http://localhost:8000/dashboard/"
echo "Admin Token:   $SPENDSHIELD_ADMIN_TOKEN"

"$ROOT_DIR/.venv/bin/uvicorn" services.control_plane_app:app --host 0.0.0.0 --port 8000 &
CP_PID=$!
PORT=8002 node "$ROOT_DIR/services/router/dist/src/server.js" &
RT_PID=$!
PORT=8001 node "$ROOT_DIR/services/edge-gateway/dist/src/server.js" &
GW_PID=$!

cleanup() {
  kill "$CP_PID" "$RT_PID" "$GW_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM
wait
