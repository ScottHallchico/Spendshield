#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORKER_DIR="$ROOT_DIR/services/worker-aws"
OUT_DIR="$ROOT_DIR/build"
STAGE_DIR="$OUT_DIR/worker-aws-stage"
ZIP_PATH="$OUT_DIR/worker-aws.zip"

mkdir -p "$OUT_DIR"
rm -rf "$STAGE_DIR" "$ZIP_PATH"
mkdir -p "$STAGE_DIR"

npm run build --workspace=@spendshield/worker-aws --prefix "$ROOT_DIR"

cp -r "$WORKER_DIR/dist/src/"* "$STAGE_DIR/"
cp "$WORKER_DIR/package.json" "$STAGE_DIR/package.json"

python3 - <<PY
import os, zipfile
stage = "$STAGE_DIR"
zip_path = "$ZIP_PATH"
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
    for root, _, files in os.walk(stage):
        for f in files:
            full = os.path.join(root, f)
            rel = os.path.relpath(full, stage)
            zf.write(full, rel)
print(f"Packaged Lambda zip: {zip_path}")
PY
