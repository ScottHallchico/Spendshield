import test from "node:test";
import assert from "node:assert/strict";
import { handleAwsRequest, handler, isAuthorizedInternal, resetWarmState } from "../src/index.js";

test("worker-aws handles cold start and degraded mode", () => {
  resetWarmState();
  const r1 = handleAwsRequest("/api/compute", false);
  const r2 = handleAwsRequest("/api/compute", true);
  assert.equal(r1.coldStart, true);
  assert.equal(r2.coldStart, false);
  assert.equal(r2.degraded, true);
  assert.ok(r2.durationMs < r1.durationMs);
});

test("worker-aws Lambda handler enforces internal auth when configured", async () => {
  const prev = process.env.SPENDSHIELD_INTERNAL_TOKEN;
  process.env.SPENDSHIELD_INTERNAL_TOKEN = "secret-tok";
  try {
    assert.equal(isAuthorizedInternal({ "x-internal-auth": "secret-tok" }), true);
    assert.equal(isAuthorizedInternal({ "x-internal-auth": "wrong" }), false);

    const denied = await handler({ rawPath: "/api/compute", headers: {} });
    assert.equal(denied.statusCode, 403);

    const allowed = await handler({
      rawPath: "/api/compute",
      headers: { "x-internal-auth": "secret-tok" },
    });
    assert.equal(allowed.statusCode, 200);
  } finally {
    if (prev === undefined) delete process.env.SPENDSHIELD_INTERNAL_TOKEN;
    else process.env.SPENDSHIELD_INTERNAL_TOKEN = prev;
  }
});
