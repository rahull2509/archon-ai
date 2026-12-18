import http from "k6/http";
import { check, sleep } from "k6";

/**
 * ARCHON AI — Production SLO Load & Smoke Test (k6)
 *
 * Usage:
 *   BASE_URL=https://staging-api.archon.ai k6 run infra/loadtest/k6_smoke_and_load.js
 *   BASE_URL=http://localhost:8000 AUTH_TOKEN=$TOKEN ORG_ID=$ORG PROJECT_ID=$PRJ MODEL_ID=$MDL \
 *     k6 run infra/loadtest/k6_smoke_and_load.js
 */

export const options = {
  scenarios: {
    health_and_catalog: {
      executor: "ramping-vus",
      startVUs: 2,
      stages: [
        { duration: "30s", target: 20 },
        { duration: "1m", target: 50 },
        { duration: "30s", target: 0 },
      ],
      exec: "publicProbes",
    },
    authenticated_studio_reads: {
      executor: "constant-vus",
      vus: __ENV.AUTH_TOKEN ? 10 : 1,
      duration: "1m",
      exec: "studioWorkflow",
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.01"],
    "http_req_duration{group:::health}": ["p(95)<120"],
    "http_req_duration{group:::catalog}": ["p(95)<250"],
    "http_req_duration{group:::studio_read}": ["p(95)<350"],
    "http_req_duration{group:::construction_qto}": ["p(95)<1200"],
  },
};

const BASE = (__ENV.BASE_URL || "http://localhost:8000").replace(/\/$/, "");
const TOKEN = __ENV.AUTH_TOKEN || "";
const ORG_ID = __ENV.ORG_ID || "";
const PROJECT_ID = __ENV.PROJECT_ID || "";
const MODEL_ID = __ENV.MODEL_ID || "";

export function publicProbes() {
  const hz = http.get(`${BASE}/healthz`, { tags: { group: "::health" } });
  check(hz, {
    "healthz 200": (r) => r.status === 200,
    "has security headers": (r) =>
      r.headers["X-Content-Type-Options"] === "nosniff" &&
      r.headers["X-Frame-Options"] === "DENY",
  });

  const plans = http.get(`${BASE}/v1/billing/plans`, { tags: { group: "::catalog" } });
  check(plans, { "plans 200": (r) => r.status === 200 });

  sleep(0.5);
}

export function studioWorkflow() {
  if (!TOKEN || !ORG_ID || !PROJECT_ID || !MODEL_ID) {
    sleep(1);
    return;
  }
  const headers = {
    Authorization: `Bearer ${TOKEN}`,
    "Content-Type": "application/json",
  };

  const modelRes = http.get(
    `${BASE}/v1/orgs/${ORG_ID}/projects/${PROJECT_ID}/models/${MODEL_ID}`,
    { headers, tags: { group: "::studio_read" } }
  );
  check(modelRes, { "model fetch 200": (r) => r.status === 200 });

  const qtoRes = http.post(
    `${BASE}/v1/orgs/${ORG_ID}/projects/${PROJECT_ID}/models/${MODEL_ID}/construction/estimate`,
    JSON.stringify({ region_code: "US-NAT" }),
    { headers, tags: { group: "::construction_qto" } }
  );
  check(qtoRes, { "estimate 201": (r) => r.status === 201 });

  sleep(1);
}
