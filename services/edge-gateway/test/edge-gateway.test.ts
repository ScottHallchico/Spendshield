import test from "node:test";
import assert from "node:assert/strict";
import { EdgeGateway, identityHashFor } from "../src/index.js";

test("EdgeGateway rejects unauthenticated non-health request", () => {
  const gw = new EdgeGateway();
  const res = gw.processRequest({ endpoint: "/api/compute", payloadBytes: 120 });
  assert.equal(res.allowed, false);
  assert.equal(res.statusCode, 401);
  assert.equal(res.feature.is_authenticated, false);
});

test("EdgeGateway extracts features without raw payload and enforces tenant RPM cap", () => {
  const gw = new EdgeGateway(undefined, 100);
  gw.updateTenantLimits({ "tenant-a": 2 });

  const baseNow = 1_700_000_000_000;
  const r1 = gw.processRequest({ endpoint: "/api/compute", apiKey: "sk-tenant-a-valid", payloadBytes: 2048, nowMs: baseNow });
  const r2 = gw.processRequest({ endpoint: "/api/report", apiKey: "sk-tenant-a-valid", payloadBytes: 2048, nowMs: baseNow + 100 });
  const r3 = gw.processRequest({ endpoint: "/api/compute", apiKey: "sk-tenant-a-valid", payloadBytes: 2048, nowMs: baseNow + 200 });

  assert.equal(r1.allowed, true);
  assert.equal(r1.feature.payload_size_bucket, "medium");
  assert.equal(r2.allowed, true);
  assert.equal(r3.allowed, false);
  assert.equal(r3.statusCode, 429);
});


test("EdgeGateway stamps stable salted identity_hash without leaking raw key", () => {
  const gw = new EdgeGateway();
  const rA1 = gw.processRequest({ endpoint: "/api/compute", apiKey: "sk-tenant-a-valid" });
  const rA2 = gw.processRequest({ endpoint: "/api/report", apiKey: "sk-tenant-a-valid" });
  const rB = gw.processRequest({ endpoint: "/api/compute", apiKey: "sk-tenant-b-valid" });

  assert.equal(rA1.feature.identity_hash, rA2.feature.identity_hash);
  assert.notEqual(rA1.feature.identity_hash, rB.feature.identity_hash);
  assert.equal(rA1.feature.identity_hash.length, 16);
  assert.ok(!rA1.feature.identity_hash.includes("sk-tenant-a"));
  assert.equal(identityHashFor("key:sk-tenant-a-valid"), rA1.feature.identity_hash);
});
