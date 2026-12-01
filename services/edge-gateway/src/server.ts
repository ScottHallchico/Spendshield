import http from "node:http";
import { EdgeGateway, IncomingRequest } from "./index.js";

const PORT = Number(process.env.PORT ?? 8001);
const ROUTER_URL = process.env.ROUTER_URL ?? "http://localhost:8002";
const TELEMETRY_URL = process.env.TELEMETRY_URL ?? "http://localhost:8000/telemetry/ingest";

const gateway = new EdgeGateway();

async function emitFeature(feature: unknown): Promise<void> {
  try {
    await fetch(TELEMETRY_URL, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ source: "edge-gateway", events: [feature] }),
    });
  } catch {
    // Telemetry is best-effort async so control plane outages do not break the edge
  }
}

export const server = http.createServer(async (req, res) => {
  if (req.method === "GET" && req.url === "/health") {
    res.writeHead(200, { "content-type": "application/json" });
    res.end(JSON.stringify({ status: "ok", service: "edge-gateway" }));
    return;
  }

  const chunks: Buffer[] = [];
  for await (const chunk of req) chunks.push(chunk as Buffer);
  const rawBody = Buffer.concat(chunks);

  const incoming: IncomingRequest = {
    endpoint: req.url ?? "/api/compute",
    apiKey: req.headers["x-api-key"] as string | undefined,
    jwtToken: (req.headers["authorization"] as string | undefined)?.replace(/^Bearer\s+/i, ""),
    tenant: req.headers["x-tenant-id"] as string | undefined,
    residencyTag: (req.headers["x-residency"] as string | undefined) ?? "global",
    payloadBytes: rawBody.length,
  };

  const result = gateway.processRequest(incoming);
  void emitFeature(result.feature);

  if (!result.allowed) {
    res.writeHead(result.statusCode, { "content-type": "application/json" });
    res.end(JSON.stringify({ error: result.reason, request_id: result.feature.request_id }));
    return;
  }

  try {
    const upstream = await fetch(`${ROUTER_URL}/route`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ feature: result.feature }),
    });
    const text = await upstream.text();
    res.writeHead(upstream.status, { "content-type": "application/json" });
    res.end(text);
  } catch {
    res.writeHead(502, { "content-type": "application/json" });
    res.end(JSON.stringify({ error: "router_unavailable" }));
  }
});

if (import.meta.url === `file://${process.argv[1]}` || process.argv[1]?.endsWith("server.js")) {
  server.listen(PORT, () => {
    console.log(`[edge-gateway] listening on :${PORT}`);
  });
}
