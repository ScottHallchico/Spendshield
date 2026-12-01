import test from "node:test";
import assert from "node:assert/strict";
import { QuarantinePool } from "../src/index.js";

test("QuarantinePool enforces hard concurrency cap and sheds overflow with 429", async () => {
  const pool = new QuarantinePool(2);
  const results = await Promise.all([
    pool.handle("/api/compute", 30),
    pool.handle("/api/compute", 30),
    pool.handle("/api/compute", 30),
  ]);

  const okCount = results.filter((r) => r.statusCode === 200).length;
  const shedCount = results.filter((r) => r.statusCode === 429).length;
  assert.equal(okCount, 2);
  assert.equal(shedCount, 1);
});
