import test from "node:test";
import assert from "node:assert/strict";
import { handleGcpRequest, isAuthorizedInternal, resetContainerState } from "../src/index.js";

test("worker-gcp serves endpoints and reports Cloud Run metadata", () => {
  resetContainerState();
  const r1 = handleGcpRequest("/api/report", false, "us-central1");
  assert.equal(r1.cloud, "gcp");
  assert.equal(r1.region, "us-central1");
  assert.equal(r1.coldStart, true);
});

test("worker-gcp enforces internal auth when configured", () => {
  const prev = process.env.SPENDSHIELD_INTERNAL_TOKEN;
  process.env.SPENDSHIELD_INTERNAL_TOKEN = "secret-tok";
  try {
    assert.equal(isAuthorizedInternal({ "X-Internal-Auth": "secret-tok" }), true);
    assert.equal(isAuthorizedInternal({}), false);
  } finally {
    if (prev === undefined) delete process.env.SPENDSHIELD_INTERNAL_TOKEN;
    else process.env.SPENDSHIELD_INTERNAL_TOKEN = prev;
  }
});
