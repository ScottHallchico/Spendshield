import http from "node:http";
import net from "node:net";
import { RouterConfig, WeightedRouter } from "./index.js";

// Increase Happy Eyeballs connect timeout so Node 20+ reaches cross-region AWS Lambda / Cloud Run endpoints reliably
if (typeof net.setDefaultAutoSelectFamilyAttemptTimeout === "function") {
  net.setDefaultAutoSelectFamilyAttemptTimeout(2000);
}

const PORT = Number(process.env.PORT ?? 8002);
const AWS_WORKER_URL = process.env.AWS_WORKER_URL ?? "http://localhost:8003";
const GCP_WORKER_URL = process.env.GCP_WORKER_URL ?? "http://localhost:8004";
const QUARANTINE_URL = process.env.QUARANTINE_URL ?? "http://localhost:8005";
const CONTROL_PLANE_URL = process.env.CONTROL_PLANE_URL ?? "http://localhost:8000";

const router = new WeightedRouter();

function internalToken(): string | undefined {
  return process.env.SPENDSHIELD_INTERNAL_TOKEN || undefined;
}

function isAuthorizedInternal(headers: http.IncomingHttpHeaders): boolean {
  const expected = internalToken();
  if (!expected) return true;
  const actual = headers["x-internal-auth"];
  return (Array.isArray(actual) ? actual[0] : actual) === expected;
}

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

async function emitCompletedTelemetry(
  feature: Record<string, unknown>,
  route: string,
  latencyMs: number,
  statusCode: number,
  coldStart: boolean,
  score: number
): Promise<void> {
  const headers: Record<string, string> = { "content-type": "application/json" };
  const adminToken = process.env.SPENDSHIELD_ADMIN_TOKEN;
  if (adminToken) headers["authorization"] = `Bearer ${adminToken}`;
  const tok = internalToken();
  if (tok) headers["x-internal-auth"] = tok;

  try {
    await fetch(`${CONTROL_PLANE_URL}/telemetry/ingest`, {
      method: "POST",
      headers,
      body: JSON.stringify({
        source: "router",
        events: [
          {
            ...feature,
            score,
            route,
            latency_ms: latencyMs,
            status_code: statusCode,
            cold_start: coldStart,
          },
        ],
      }),
    });
  } catch {
    // Best-effort async telemetry
  }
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
  const body = JSON.parse(bodyStr) as {
    feature?: Record<string, unknown>;
    config?: RouterConfig;
    identity_hashes?: string[];
    version?: number;
  };

  if (req.method === "POST" && req.url === "/config") {
    if (!isAuthorizedInternal(req.headers)) {
      res.writeHead(403, { "content-type": "application/json" });
      res.end(JSON.stringify({ error: "forbidden_internal_auth" }));
      return;
    }
    if (body.config) router.updateConfig(body.config);
    res.writeHead(200, { "content-type": "application/json" });
    res.end(JSON.stringify({ updated: true, config: router.getConfig() }));
    return;
  }

  if (req.method === "POST" && req.url === "/config/trust") {
    if (!isAuthorizedInternal(req.headers)) {
      res.writeHead(403, { "content-type": "application/json" });
      res.end(JSON.stringify({ error: "forbidden_internal_auth" }));
      return;
    }
    const hashes = Array.isArray(body.identity_hashes) ? body.identity_hashes.map(String) : [];
    router.setTrustedIdentities(hashes);
    res.writeHead(200, { "content-type": "application/json" });
    res.end(JSON.stringify({ updated: true, trusted_count: router.trustedCount(), version: body.version ?? null }));
    return;
  }

  if (req.method === "POST" && req.url === "/route") {
    const feature = body.feature ?? {};
    const score = await scoreFeature(feature);
    const endpoint = String(feature.endpoint ?? "/api/compute");
    const decision = router.decide({
      requestId: String(feature.request_id ?? "unknown"),
      endpoint,
      legitimacyScore: score,
      residencyTag: String(feature.residency_tag ?? "global"),
      tenant: typeof feature.tenant === "string" ? feature.tenant : undefined,
      identityHash: typeof feature.identity_hash === "string" ? feature.identity_hash : undefined,
      requestsPerMin: typeof feature.requests_per_min === "number" ? feature.requests_per_min : undefined,
    });

    if (decision.target === "blocked") {
      void emitCompletedTelemetry(feature, "blocked", 1, 403, false, score);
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

    const targetUrl = `${baseUrl.replace(/\/+$/, "")}${endpoint.startsWith("/") ? endpoint : `/${endpoint}`}`;
    const headers: Record<string, string> = {
      "content-type": "application/json",
      "x-degraded": decision.degraded ? "1" : "0",
    };
    const tok = internalToken();
    if (tok) headers["x-internal-auth"] = tok;

    const startedAt = Date.now();
    try {
      const upstream = await fetch(targetUrl, {
        method: "POST",
        headers,
        body: JSON.stringify({ request_id: feature.request_id }),
      });
      const latencyMs = Math.max(1, Date.now() - startedAt);
      const coldStart = upstream.headers.get("x-spendshield-cold-start") === "1";
      const payload = await upstream.text();
      void emitCompletedTelemetry(feature, decision.target, latencyMs, upstream.status, coldStart, score);

      res.writeHead(upstream.status, {
        "content-type": "application/json",
        "x-spendshield-route": decision.target,
        "x-spendshield-score": score.toFixed(3),
        "x-spendshield-latency-ms": String(latencyMs),
      });
      res.end(payload);
    } catch {
      const latencyMs = Math.max(1, Date.now() - startedAt);
      void emitCompletedTelemetry(feature, decision.target, latencyMs, 502, false, score);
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
