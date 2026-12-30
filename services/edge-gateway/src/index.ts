import crypto from "node:crypto";

export interface ResolvedAuth {
  tenant: string;
  tokenAgeSec: number;
  isAuthenticated: boolean;
}

export interface IncomingRequest {
  requestId?: string;
  tenant?: string;
  endpoint: string;
  apiKey?: string;
  jwtToken?: string;
  payloadBytes?: number;
  residencyTag?: string;
  nowMs?: number;
  resolvedAuth?: ResolvedAuth;
}

export interface RequestFeature {
  request_id: string;
  ts: string;
  tenant: string;
  endpoint: string;
  token_age_sec: number;
  payload_size_bucket: "small" | "medium" | "large" | "xl";
  rate_bucket: "low" | "normal" | "elevated" | "burst" | "extreme";
  requests_per_min: number;
  unique_endpoints_ratio: number;
  error_ratio_recent: number;
  is_authenticated: boolean;
  residency_tag: string;
  identity_hash: string;
}

export function identityHashFor(principal: string, salt = process.env.IDENTITY_HASH_SALT ?? "spendshield-default-salt"): string {
  return crypto.createHash("sha256").update(`${salt}:${principal}`).digest("hex").slice(0, 16);
}

function extractJwtSub(jwtToken: string): string {
  try {
    const parts = jwtToken.split(".");
    if (parts.length !== 3) return "unknown";
    const json = Buffer.from(parts[1], "base64url").toString("utf-8");
    const payload = JSON.parse(json) as { sub?: unknown };
    return typeof payload.sub === "string" && payload.sub.length > 0 ? payload.sub : "unknown";
  } catch {
    return "unknown";
  }
}

export interface EdgeAuthResult {
  allowed: boolean;
  statusCode: number;
  reason?: string;
  feature: RequestFeature;
}

export interface ApiKeyRecord {
  tenant: string;
  createdAtMs: number;
  active: boolean;
}

export function bucketPayloadSize(bytes: number): "small" | "medium" | "large" | "xl" {
  if (bytes < 1024) return "small";
  if (bytes < 16_384) return "medium";
  if (bytes < 131_072) return "large";
  return "xl";
}

export function bucketRate(rpm: number): "low" | "normal" | "elevated" | "burst" | "extreme" {
  if (rpm < 20) return "low";
  if (rpm < 60) return "normal";
  if (rpm < 150) return "elevated";
  if (rpm < 400) return "burst";
  return "extreme";
}

export class EdgeGateway {
  private readonly apiKeys: Map<string, ApiKeyRecord>;
  private readonly tenantHits: Map<string, number[]> = new Map();
  private readonly tenantEndpoints: Map<string, string[]> = new Map();
  private readonly tenantLimitsRpm: Map<string, number> = new Map();
  private readonly defaultLimitRpm: number;

  constructor(
    apiKeys?: Record<string, ApiKeyRecord>,
    defaultLimitRpm = 600
  ) {
    this.defaultLimitRpm = defaultLimitRpm;
    this.apiKeys = new Map(
      Object.entries(
        apiKeys ?? {
          "sk-tenant-a-valid": {
            tenant: "tenant-a",
            createdAtMs: Date.now() - 86_400_000 * 30,
            active: true,
          },
          "sk-tenant-b-valid": {
            tenant: "tenant-b",
            createdAtMs: Date.now() - 86_400_000 * 14,
            active: true,
          },
          "sk-tenant-new": {
            tenant: "tenant-suspicious",
            createdAtMs: Date.now() - 60_000,
            active: true,
          },
        }
      )
    );
  }

  public hasLocalApiKey(key: string): boolean {
    return this.apiKeys.has(key);
  }

  public updateTenantLimits(limits: Record<string, number>): void {
    this.tenantLimitsRpm.clear();
    for (const [tenant, rpm] of Object.entries(limits)) {
      if (rpm > 0) this.tenantLimitsRpm.set(tenant, rpm);
    }
  }

  public processRequest(req: IncomingRequest): EdgeAuthResult {
    const nowMs = req.nowMs ?? Date.now();
    const requestId = req.requestId ?? crypto.randomUUID();

    // Authenticate via external resolved auth, local API key, or bearer token
    let tenant = req.tenant ?? "anonymous";
    let tokenAgeSec = 0;
    let isAuthenticated = false;
    let principal = "anon";

    if (req.resolvedAuth && req.resolvedAuth.isAuthenticated) {
      tenant = req.resolvedAuth.tenant;
      tokenAgeSec = Math.max(0, req.resolvedAuth.tokenAgeSec);
      isAuthenticated = true;
      principal = req.apiKey ? `key:${req.apiKey}` : `tenant:${tenant}`;
    } else if (req.apiKey && this.apiKeys.has(req.apiKey)) {
      const rec = this.apiKeys.get(req.apiKey)!;
      if (rec.active) {
        tenant = rec.tenant;
        tokenAgeSec = Math.max(0, (nowMs - rec.createdAtMs) / 1000);
        isAuthenticated = true;
        principal = `key:${req.apiKey}`;
      }
    } else if (req.jwtToken && req.jwtToken.startsWith("eyJ") && req.jwtToken.split(".").length === 3) {
      isAuthenticated = true;
      tokenAgeSec = 3600;
      principal = `jwt:${extractJwtSub(req.jwtToken)}`;
    }

    // Track sliding 60s window per tenant
    const hits = (this.tenantHits.get(tenant) ?? []).filter((t) => nowMs - t <= 60_000);
    hits.push(nowMs);
    this.tenantHits.set(tenant, hits);

    const endpoints = this.tenantEndpoints.get(tenant) ?? [];
    endpoints.push(req.endpoint);
    if (endpoints.length > 50) endpoints.shift();
    this.tenantEndpoints.set(tenant, endpoints);

    const uniqueRatio = endpoints.length > 0 ? new Set(endpoints).size / endpoints.length : 1.0;
    const rpm = hits.length;
    const payloadBytes = Math.max(0, req.payloadBytes ?? 256);

    const feature: RequestFeature = {
      request_id: requestId,
      ts: new Date(nowMs).toISOString(),
      tenant,
      endpoint: req.endpoint,
      token_age_sec: Number(tokenAgeSec.toFixed(2)),
      payload_size_bucket: bucketPayloadSize(payloadBytes),
      rate_bucket: bucketRate(rpm),
      requests_per_min: rpm,
      unique_endpoints_ratio: Number(uniqueRatio.toFixed(3)),
      error_ratio_recent: 0.0,
      is_authenticated: isAuthenticated,
      residency_tag: req.residencyTag ?? "global",
      identity_hash: identityHashFor(principal),
    };

    if (!isAuthenticated && req.endpoint !== "/health") {
      return {
        allowed: false,
        statusCode: 401,
        reason: "invalid_or_missing_credentials",
        feature,
      };
    }

    const limit = this.tenantLimitsRpm.get(tenant) ?? this.defaultLimitRpm;
    if (rpm > limit) {
      return {
        allowed: false,
        statusCode: 429,
        reason: `rate_limit_exceeded:${rpm}>${limit}`,
        feature,
      };
    }

    return {
      allowed: true,
      statusCode: 200,
      feature,
    };
  }
}
