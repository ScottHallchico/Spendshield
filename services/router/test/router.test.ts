import test from "node:test";
import assert from "node:assert/strict";
import { WeightedRouter } from "../src/index.js";

test("WeightedRouter diverts suspicious traffic to quarantine and blocks severe abuse", () => {
  const router = new WeightedRouter();
  const blocked = router.decide({ requestId: "r1", endpoint: "/api/compute", legitimacyScore: 0.1 });
  const quarantined = router.decide({ requestId: "r2", endpoint: "/api/compute", legitimacyScore: 0.35 });
  const legitAws = router.decide({ requestId: "r3", endpoint: "/api/compute", legitimacyScore: 0.9, sampleUnit: 0.2 });
  const legitGcp = router.decide({ requestId: "r4", endpoint: "/api/compute", legitimacyScore: 0.9, sampleUnit: 0.8 });

  assert.equal(blocked.target, "blocked");
  assert.equal(quarantined.target, "quarantine");
  assert.equal(quarantined.degraded, true);
  assert.equal(legitAws.target, "aws");
  assert.equal(legitGcp.target, "gcp");
});

test("WeightedRouter honours residency tags and canary slice", () => {
  const router = new WeightedRouter({
    weights: { aws: 100, gcp: 0 },
    canary_pct: 100,
    canary_weights: { aws: 0, gcp: 100 },
  });

  const eu = router.decide({ requestId: "eu-1", endpoint: "/api/report", legitimacyScore: 0.95, residencyTag: "eu" });
  const canary = router.decide({ requestId: "global-1", endpoint: "/api/compute", legitimacyScore: 0.95, sampleUnit: 0.5 });

  assert.equal(eu.target, "gcp");
  assert.equal(canary.target, "gcp");
  assert.equal(canary.canaryApplied, true);
});
