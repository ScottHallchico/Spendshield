export interface WorkerResponse {
  statusCode: number;
  cloud: "aws";
  endpoint: string;
  degraded: boolean;
  coldStart: boolean;
  durationMs: number;
  data: Record<string, unknown>;
}

let isWarm = false;

export function resetWarmState(): void {
  isWarm = false;
}

export function isAuthorizedInternal(headers?: Record<string, string | string[] | undefined>): boolean {
  const expected = process.env.SPENDSHIELD_INTERNAL_TOKEN;
  if (!expected) return true;
  if (!headers) return false;
  for (const [k, v] of Object.entries(headers)) {
    if (k.toLowerCase() === "x-internal-auth") {
      return (Array.isArray(v) ? v[0] : v) === expected;
    }
  }
  return false;
}

export function handleAwsRequest(endpoint: string, degraded = false): WorkerResponse {
  const coldStart = !isWarm;
  isWarm = true;

  if (endpoint === "/health") {
    return {
      statusCode: 200,
      cloud: "aws",
      endpoint,
      degraded: false,
      coldStart: false,
      durationMs: 4,
      data: { ok: true, runtime: "aws-lambda-nodejs22" },
    };
  }

  if (endpoint === "/api/report") {
    const baseMs = degraded ? 32 : 235;
    return {
      statusCode: 200,
      cloud: "aws",
      endpoint,
      degraded,
      coldStart,
      durationMs: baseMs + (coldStart ? 280 : 0),
      data: {
        report_mode: degraded ? "cached_summary" : "full_aggregation",
        rows: degraded ? 10 : 500,
      },
    };
  }

  const baseMs = degraded ? 22 : 108;
  return {
    statusCode: 200,
    cloud: "aws",
    endpoint: "/api/compute",
    degraded,
    coldStart,
    durationMs: baseMs + (coldStart ? 220 : 0),
    data: {
      result: degraded ? "approx_cached" : "exact_computed",
      units: degraded ? 1 : 64,
    },
  };
}

// AWS Lambda / Function URL entrypoint adapter
export async function handler(event: {
  rawPath?: string;
  requestContext?: { http?: { path?: string } };
  headers?: Record<string, string>;
}) {
  const path = event.rawPath ?? event.requestContext?.http?.path ?? "/api/compute";
  if (path !== "/health" && !isAuthorizedInternal(event.headers)) {
    return {
      statusCode: 403,
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ error: "forbidden_internal_auth" }),
    };
  }
  const degraded = event.headers?.["x-degraded"] === "1" || event.headers?.["X-Degraded"] === "1";
  const result = handleAwsRequest(path, degraded);
  return {
    statusCode: result.statusCode,
    headers: {
      "content-type": "application/json",
      "x-spendshield-cold-start": result.coldStart ? "1" : "0",
    },
    body: JSON.stringify(result),
  };
}
