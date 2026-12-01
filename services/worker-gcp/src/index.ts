export interface GcpWorkerResponse {
  statusCode: number;
  cloud: "gcp";
  region: string;
  endpoint: string;
  degraded: boolean;
  coldStart: boolean;
  durationMs: number;
  data: Record<string, unknown>;
}

let containerReady = false;

export function resetContainerState(): void {
  containerReady = false;
}

export function handleGcpRequest(
  endpoint: string,
  degraded = false,
  region = process.env.GCP_REGION ?? "asia-south1"
): GcpWorkerResponse {
  const coldStart = !containerReady;
  containerReady = true;

  if (endpoint === "/health") {
    return {
      statusCode: 200,
      cloud: "gcp",
      region,
      endpoint,
      degraded: false,
      coldStart: false,
      durationMs: 3,
      data: { ok: true, runtime: "gcp-cloud-run-nodejs22" },
    };
  }

  if (endpoint === "/api/report") {
    const baseMs = degraded ? 28 : 210;
    return {
      statusCode: 200,
      cloud: "gcp",
      region,
      endpoint,
      degraded,
      coldStart,
      durationMs: baseMs + (coldStart ? 240 : 0),
      data: {
        report_mode: degraded ? "cached_summary" : "full_aggregation",
        rows: degraded ? 10 : 500,
      },
    };
  }

  const baseMs = degraded ? 20 : 96;
  return {
    statusCode: 200,
    cloud: "gcp",
    region,
    endpoint: "/api/compute",
    degraded,
    coldStart,
    durationMs: baseMs + (coldStart ? 190 : 0),
    data: {
      result: degraded ? "approx_cached" : "exact_computed",
      units: degraded ? 1 : 64,
    },
  };
}
