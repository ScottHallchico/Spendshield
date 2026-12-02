import http from "node:http";
import { QuarantinePool } from "./index.js";

const PORT = Number(process.env.PORT ?? 8080);
const pool = new QuarantinePool(Number(process.env.QUARANTINE_MAX_CONCURRENCY ?? 5));

function isAuthorizedInternal(headers: http.IncomingHttpHeaders): boolean {
  const expected = process.env.SPENDSHIELD_INTERNAL_TOKEN;
  if (!expected) return true;
  const actual = headers["x-internal-auth"];
  return (Array.isArray(actual) ? actual[0] : actual) === expected;
}

export const server = http.createServer(async (req, res) => {
  if (req.method === "GET" && req.url === "/health") {
    res.writeHead(200, { "content-type": "application/json" });
    res.end(JSON.stringify({ status: "ok", service: "quarantine-pool", active: pool.getActiveCount() }));
    return;
  }

  if (!isAuthorizedInternal(req.headers)) {
    res.writeHead(403, { "content-type": "application/json" });
    res.end(JSON.stringify({ error: "forbidden_internal_auth" }));
    return;
  }

  const result = await pool.handle(req.url ?? "/api/compute", 10);
  res.writeHead(result.statusCode, {
    "content-type": "application/json",
    "x-spendshield-cold-start": "0",
  });
  res.end(JSON.stringify(result));
});

if (import.meta.url === `file://${process.argv[1]}` || process.argv[1]?.endsWith("server.js")) {
  server.listen(PORT, () => {
    console.log(`[quarantine-pool] listening on :${PORT}`);
  });
}
