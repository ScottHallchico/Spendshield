import http from "k6/http";
import { check, sleep } from "k6";

const SCHEDULE = __ENV.SCHEDULE_JSON ? JSON.parse(open(__ENV.SCHEDULE_JSON)) : null;

export const options = SCHEDULE
  ? {
      scenarios: {
        replay_schedule: {
          executor: "shared-iterations",
          vus: Math.min(10, Math.max(1, Number(__ENV.VUS || 4))),
          iterations: SCHEDULE.length,
          maxDuration: "2m",
          exec: "scheduledTraffic",
        },
      },
    }
  : {
      scenarios: {
        legit_users: {
          executor: "constant-vus",
          vus: 5,
          duration: "30s",
          exec: "legitTraffic",
        },
        dow_burst: {
          executor: "ramping-vus",
          startVUs: 0,
          stages: [
            { duration: "10s", target: 20 },
            { duration: "15s", target: 20 },
            { duration: "5s", target: 0 },
          ],
          exec: "attackTraffic",
        },
      },
    };

const EDGE_URL = __ENV.EDGE_URL || "http://localhost:8001";

const PAYLOAD_BYTES = {
  small: "x".repeat(256),
  medium: "x".repeat(4096),
  large: "x".repeat(32768),
  xl: "x".repeat(65536),
};

export function scheduledTraffic() {
  const idx = (__ITER % SCHEDULE.length);
  const item = SCHEDULE[idx];
  const body = PAYLOAD_BYTES[item.payload_size_bucket] || PAYLOAD_BYTES.small;
  const res = http.post(`${EDGE_URL}${item.endpoint}`, body, {
    headers: {
      "Content-Type": "application/json",
      "x-api-key": item.api_key || "sk-tenant-a-valid",
      "x-residency": item.residency_tag || "global",
      "x-request-id": item.request_id || "",
    },
  });
  check(res, { "scheduled handled (200/401/403/429)": (r) => [200, 401, 403, 429].includes(r.status) });
}

export function legitTraffic() {
  const res = http.post(`${EDGE_URL}/api/compute`, JSON.stringify({ work: 1 }), {
    headers: {
      "Content-Type": "application/json",
      "x-api-key": "sk-tenant-a-valid",
      "x-residency": "global",
    },
  });
  check(res, { "legit status 200": (r) => r.status === 200 });
  sleep(0.5);
}

export function attackTraffic() {
  const res = http.post(`${EDGE_URL}/api/report`, "x".repeat(65536), {
    headers: {
      "Content-Type": "application/json",
      "x-api-key": "sk-tenant-new",
    },
  });
  check(res, { "attack contained (200/403/429)": (r) => [200, 403, 429].includes(r.status) });
}
