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


test("WeightedRouter applies cohort rules using trusted identity set", () => {
  const router = new WeightedRouter({
    cohort_rules: [
      { tenant: "tenant-public", cohort: "trusted", mode: "throttle", max_rpm: 60 },
      { tenant: "tenant-public", cohort: "untrusted", mode: "quarantine" },
    ],
  });
  router.setTrustedIdentities(["trusted-id-1"]);

  // Untrusted high-score request on tenant-public is quarantined
  const untrusted = router.decide({
    requestId: "u-1",
    endpoint: "/api/compute",
    legitimacyScore: 0.92,
    tenant: "tenant-public",
    identityHash: "untrusted-id-9",
    requestsPerMin: 30,
  });
  assert.equal(untrusted.target, "quarantine");
  assert.equal(untrusted.degraded, true);

  // Trusted identity within RPM cap passes to normal cloud routing
  const trustedOk = router.decide({
    requestId: "t-1",
    endpoint: "/api/compute",
    legitimacyScore: 0.92,
    tenant: "tenant-public",
    identityHash: "trusted-id-1",
    requestsPerMin: 40,
    sampleUnit: 0.2,
  });
  assert.equal(trustedOk.target, "aws");

  // Trusted identity exceeding RPM cap is throttled (blocked)
  const trustedHigh = router.decide({
    requestId: "t-2",
    endpoint: "/api/compute",
    legitimacyScore: 0.92,
    tenant: "tenant-public",
    identityHash: "trusted-id-1",
    requestsPerMin: 95,
  });
  assert.equal(trustedHigh.target, "blocked");
});
