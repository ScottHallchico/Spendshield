import http from "node:http";
import { handleGcpRequest } from "./index.js";

const PORT = Number(process.env.PORT ?? 8004);

export const server = http.createServer((req, res) => {
  const endpoint = req.url ?? "/api/compute";
  const degraded = req.headers["x-degraded"] === "1";
  const result = handleGcpRequest(endpoint, degraded);
  res.writeHead(result.statusCode, { "content-type": "application/json" });
  res.end(JSON.stringify(result));
});

if (import.meta.url === `file://${process.argv[1]}` || process.argv[1]?.endsWith("server.js")) {
  server.listen(PORT, () => {
    console.log(`[worker-gcp] listening on :${PORT}`);
  });
}
