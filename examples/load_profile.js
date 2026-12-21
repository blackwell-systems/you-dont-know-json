// Run with k6, not Node.js.
// tag::load[]
import http from "k6/http";
import {check} from "k6";

const duration = "10s";
const closed = {
  executor: "constant-vus", vus: 5, duration
};
const open = {
  executor: "constant-arrival-rate", rate: 50, timeUnit: "1s",
  duration, preAllocatedVUs: 5, maxVUs: 20
};

export const options = {
  scenarios: {profile: __ENV.MODEL === "open" ? open : closed},
  summaryTrendStats: ["med", "p(95)", "max"]
};

export default function () {
  const response = http.get(`${__ENV.BASE}/v1/users/user-a`);
  check(response, {
    "status is 200": r => r.status === 200,
    "right profile": r => r.json("id") === "user-a"
  });
}
// end::load[]
