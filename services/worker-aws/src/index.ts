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

// AWS Lambda entrypoint adapter
export async function handler(event: { rawPath?: string; headers?: Record<string, string> }) {
  const path = event.rawPath ?? "/api/compute";
  const degraded = event.headers?.["x-degraded"] === "1";
  const result = handleAwsRequest(path, degraded);
  return {
    statusCode: result.statusCode,
    headers: { "content-type": "application/json" },
    body: JSON.stringify(result),
  };
}
