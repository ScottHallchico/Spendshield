import test from "node:test";
import assert from "node:assert/strict";
import { handleGcpRequest, resetContainerState } from "../src/index.js";

test("worker-gcp serves endpoints and reports Cloud Run metadata", () => {
  resetContainerState();
  const r1 = handleGcpRequest("/api/report", false, "europe-west1");
  assert.equal(r1.cloud, "gcp");
  assert.equal(r1.region, "europe-west1");
  assert.equal(r1.coldStart, true);
});
