import http from "node:http";
import { QuarantinePool } from "./index.js";

const PORT = Number(process.env.PORT ?? 8005);
const pool = new QuarantinePool(Number(process.env.QUARANTINE_MAX_CONCURRENCY ?? 5));

export const server = http.createServer(async (req, res) => {
  if (req.method === "GET" && req.url === "/health") {
    res.writeHead(200, { "content-type": "application/json" });
    res.end(JSON.stringify({ status: "ok", service: "quarantine-pool", active: pool.getActiveCount() }));
    return;
  }

  const result = await pool.handle(req.url ?? "/api/compute", 10);
  res.writeHead(result.statusCode, { "content-type": "application/json" });
  res.end(JSON.stringify(result));
});

if (import.meta.url === `file://${process.argv[1]}` || process.argv[1]?.endsWith("server.js")) {
  server.listen(PORT, () => {
    console.log(`[quarantine-pool] listening on :${PORT}`);
  });
}
