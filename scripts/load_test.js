import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  vus: 5,
  duration: "60s",
  summaryTrendStats: ["avg", "med", "p(95)", "p(99)", "max"],
  thresholds: {
    http_req_failed: ["rate<0.01"],
    "http_req_duration{endpoint:similar}": ["p(99)<1000"],
    checks: ["rate>0.99"],
  },
};

export function setup() {
  const base = __ENV.API_URL || "http://host.docker.internal:8000";
  const response = http.get(`${base}/health`, { timeout: "120s" });
  if (response.status !== 200) throw new Error(`Health failed: ${response.status}`);
  return { base };
}

export default function (data) {
  const response = http.post(
    `${data.base}/similar`,
    JSON.stringify({ ingredient: "apple", top_k: 5 }),
    { headers: { "Content-Type": "application/json" }, tags: { endpoint: "similar" } },
  );
  check(response, { "recommendations returned": (r) => r.status === 200 && r.json("matches").length > 0 });
  sleep(1);
}
