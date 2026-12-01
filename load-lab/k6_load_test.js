import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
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
  const res = http.post(
    `${EDGE_URL}/api/report`,
    "x".repeat(65536),
    {
      headers: {
        "Content-Type": "application/json",
        "x-api-key": "sk-tenant-new",
      },
    }
  );
  check(res, { "attack contained (200/403/429)": (r) => [200, 403, 429].includes(r.status) });
}
