import http from "node:http";
import { RouterConfig, WeightedRouter } from "./index.js";

const PORT = Number(process.env.PORT ?? 8002);
const AWS_WORKER_URL = process.env.AWS_WORKER_URL ?? "http://localhost:8003";
const GCP_WORKER_URL = process.env.GCP_WORKER_URL ?? "http://localhost:8004";
const QUARANTINE_URL = process.env.QUARANTINE_URL ?? "http://localhost:8005";
const CONTROL_PLANE_URL = process.env.CONTROL_PLANE_URL ?? "http://localhost:8000";

const router = new WeightedRouter();

async function scoreFeature(feature: Record<string, unknown>): Promise<number> {
  try {
    const res = await fetch(`${CONTROL_PLANE_URL}/score`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(feature),
    });
    if (res.ok) {
      const data = (await res.json()) as { score?: number };
      if (typeof data.score === "number") return data.score;
    }
  } catch {
    // Fallback heuristic if control plane is momentarily unreachable
  }
  return feature.is_authenticated ? 0.85 : 0.2;
}

export const server = http.createServer(async (req, res) => {
  if (req.method === "GET" && req.url === "/health") {
    res.writeHead(200, { "content-type": "application/json" });
    res.end(JSON.stringify({ status: "ok", service: "router", config: router.getConfig() }));
    return;
  }

  const chunks: Buffer[] = [];
  for await (const chunk of req) chunks.push(chunk as Buffer);
  const bodyStr = Buffer.concat(chunks).toString("utf-8") || "{}";
  const body = JSON.parse(bodyStr) as { feature?: Record<string, unknown>; config?: RouterConfig };

  if (req.method === "POST" && req.url === "/config") {
    if (body.config) router.updateConfig(body.config);
    res.writeHead(200, { "content-type": "application/json" });
    res.end(JSON.stringify({ updated: true, config: router.getConfig() }));
    return;
  }

  if (req.method === "POST" && req.url === "/route") {
    const feature = body.feature ?? {};
    const score = await scoreFeature(feature);
    const decision = router.decide({
      requestId: String(feature.request_id ?? "unknown"),
      endpoint: String(feature.endpoint ?? "/api/compute"),
      legitimacyScore: score,
      residencyTag: String(feature.residency_tag ?? "global"),
    });

    if (decision.target === "blocked") {
      res.writeHead(403, { "content-type": "application/json" });
      res.end(JSON.stringify({ error: "blocked_by_legitimacy_policy", decision }));
      return;
    }

    const baseUrl =
      decision.target === "aws"
        ? AWS_WORKER_URL
        : decision.target === "gcp"
        ? GCP_WORKER_URL
        : QUARANTINE_URL;

    try {
      const upstream = await fetch(`${baseUrl}${String(feature.endpoint ?? "/api/compute")}`, {
        method: "POST",
        headers: {
          "content-type": "application/json",
          "x-degraded": decision.degraded ? "1" : "0",
        },
        body: JSON.stringify({ request_id: feature.request_id }),
      });
      const payload = await upstream.text();
      res.writeHead(upstream.status, {
        "content-type": "application/json",
        "x-spendshield-route": decision.target,
        "x-spendshield-score": score.toFixed(3),
      });
      res.end(payload);
    } catch {
      res.writeHead(502, { "content-type": "application/json" });
      res.end(JSON.stringify({ error: "upstream_worker_unavailable", target: decision.target }));
    }
    return;
  }

  res.writeHead(404, { "content-type": "application/json" });
  res.end(JSON.stringify({ error: "not_found" }));
});

if (import.meta.url === `file://${process.argv[1]}` || process.argv[1]?.endsWith("server.js")) {
  server.listen(PORT, () => {
    console.log(`[router] listening on :${PORT}`);
  });
}
