import http from "node:http";
import { EdgeGateway, IncomingRequest, ResolvedAuth } from "./index.js";

const PORT = Number(process.env.PORT ?? 8001);
const ROUTER_URL = process.env.ROUTER_URL ?? "http://localhost:8002";
const CONTROL_PLANE_URL = process.env.CONTROL_PLANE_URL ?? "http://localhost:8000";
const TELEMETRY_URL = process.env.TELEMETRY_URL ?? `${CONTROL_PLANE_URL}/telemetry/ingest`;

const gateway = new EdgeGateway();
const remoteKeyCache = new Map<string, { auth: ResolvedAuth | null; expiresAtMs: number }>();

function isAuthorizedInternal(headers: http.IncomingHttpHeaders): boolean {
  const expected = process.env.SPENDSHIELD_INTERNAL_TOKEN;
  if (!expected) return true;
  const actual = headers["x-internal-auth"];
  return (Array.isArray(actual) ? actual[0] : actual) === expected;
}

async function resolveRemoteApiKey(apiKey: string): Promise<ResolvedAuth | undefined> {
  const now = Date.now();
  const cached = remoteKeyCache.get(apiKey);
  if (cached && cached.expiresAtMs > now) {
    return cached.auth ?? undefined;
  }

  const headers: Record<string, string> = { "content-type": "application/json" };
  if (process.env.SPENDSHIELD_INTERNAL_TOKEN) {
    headers["x-internal-auth"] = process.env.SPENDSHIELD_INTERNAL_TOKEN;
  }

  try {
    const res = await fetch(`${CONTROL_PLANE_URL}/auth/verify-key`, {
      method: "POST",
      headers,
      body: JSON.stringify({ api_key: apiKey }),
    });
    if (res.ok) {
      const data = (await res.json()) as {
        valid?: boolean;
        tenant?: string;
        token_age_sec?: number;
      };
      const auth: ResolvedAuth | null = data.valid
        ? {
            tenant: String(data.tenant ?? "anonymous"),
            tokenAgeSec: Number(data.token_age_sec ?? 0),
            isAuthenticated: true,
          }
        : null;
      remoteKeyCache.set(apiKey, { auth, expiresAtMs: now + 60_000 });
      return auth ?? undefined;
    }
  } catch {
    // Fallback to local key table if control plane is temporarily unreachable
  }
  return undefined;
}

async function emitRejectedFeature(feature: unknown, statusCode: number): Promise<void> {
  const headers: Record<string, string> = { "content-type": "application/json" };
  if (process.env.SPENDSHIELD_ADMIN_TOKEN) {
    headers["authorization"] = `Bearer ${process.env.SPENDSHIELD_ADMIN_TOKEN}`;
  }
  if (process.env.SPENDSHIELD_INTERNAL_TOKEN) {
    headers["x-internal-auth"] = process.env.SPENDSHIELD_INTERNAL_TOKEN;
  }
  try {
    await fetch(TELEMETRY_URL, {
      method: "POST",
      headers,
      body: JSON.stringify({
        source: "edge-gateway",
        events: [{ ...(feature as Record<string, unknown>), route: "blocked", status_code: statusCode, latency_ms: 1 }],
      }),
    });
  } catch {
    // Best-effort async telemetry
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

  if (req.method === "POST" && req.url === "/config/limits") {
    if (!isAuthorizedInternal(req.headers)) {
      res.writeHead(403, { "content-type": "application/json" });
      res.end(JSON.stringify({ error: "forbidden_internal_auth" }));
      return;
    }
    try {
      const body = JSON.parse(rawBody.toString("utf-8") || "{}") as {
        tenant_rate_limits_rpm?: Record<string, number>;
      };
      gateway.updateTenantLimits(body.tenant_rate_limits_rpm ?? {});
      res.writeHead(200, { "content-type": "application/json" });
      res.end(JSON.stringify({ updated: true }));
    } catch {
      res.writeHead(400, { "content-type": "application/json" });
      res.end(JSON.stringify({ error: "invalid_json" }));
    }
    return;
  }

  const apiKey = req.headers["x-api-key"] as string | undefined;
  let resolvedAuth: ResolvedAuth | undefined;
  if (apiKey && !gateway.hasLocalApiKey(apiKey)) {
    resolvedAuth = await resolveRemoteApiKey(apiKey);
  }

  const incoming: IncomingRequest = {
    endpoint: req.url ?? "/api/compute",
    apiKey,
    jwtToken: (req.headers["authorization"] as string | undefined)?.replace(/^Bearer\s+/i, ""),
    tenant: req.headers["x-tenant-id"] as string | undefined,
    residencyTag: (req.headers["x-residency"] as string | undefined) ?? "global",
    payloadBytes: rawBody.length,
    resolvedAuth,
  };

  const result = gateway.processRequest(incoming);

  if (!result.allowed) {
    void emitRejectedFeature(result.feature, result.statusCode);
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
    const outHeaders: Record<string, string> = { "content-type": "application/json" };
    for (const h of ["x-spendshield-route", "x-spendshield-score", "x-spendshield-latency-ms"]) {
      const val = upstream.headers.get(h);
      if (val) outHeaders[h] = val;
    }
    res.writeHead(upstream.status, outHeaders);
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
