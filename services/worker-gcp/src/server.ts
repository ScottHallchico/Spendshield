import http from "node:http";
import { handleGcpRequest, isAuthorizedInternal } from "./index.js";

const PORT = Number(process.env.PORT ?? 8080);

export const server = http.createServer((req, res) => {
  const endpoint = req.url ?? "/api/compute";
  if (endpoint !== "/health" && !isAuthorizedInternal(req.headers)) {
    res.writeHead(403, { "content-type": "application/json" });
    res.end(JSON.stringify({ error: "forbidden_internal_auth" }));
    return;
  }
  const degraded = req.headers["x-degraded"] === "1";
  const result = handleGcpRequest(endpoint, degraded);
  res.writeHead(result.statusCode, {
    "content-type": "application/json",
    "x-spendshield-cold-start": result.coldStart ? "1" : "0",
  });
  res.end(JSON.stringify(result));
});

if (import.meta.url === `file://${process.argv[1]}` || process.argv[1]?.endsWith("server.js")) {
  server.listen(PORT, () => {
    console.log(`[worker-gcp] listening on :${PORT}`);
  });
}
