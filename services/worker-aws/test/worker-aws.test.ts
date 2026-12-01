import test from "node:test";
import assert from "node:assert/strict";
import { handleAwsRequest, resetWarmState } from "../src/index.js";

test("worker-aws handles cold start and degraded mode", () => {
  resetWarmState();
  const r1 = handleAwsRequest("/api/compute", false);
  const r2 = handleAwsRequest("/api/compute", true);
  assert.equal(r1.coldStart, true);
  assert.equal(r2.coldStart, false);
  assert.equal(r2.degraded, true);
  assert.ok(r2.durationMs < r1.durationMs);
});
