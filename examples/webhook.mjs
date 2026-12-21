// Both sides of a signed webhook.
// tag::send[]
import {createHmac, timingSafeEqual} from "node:crypto";
import {createServer} from "node:http";

const sign = (key, timestamp, body) =>
  createHmac("sha256", key).update(`${timestamp}.`).update(body)
    .digest("hex");

export function send(url, key, body, now = Date.now()) {
  const timestamp = Math.floor(now / 1000);
  return fetch(url, {
    method: "POST",
    headers: {"Content-Type": "application/json",
              "X-Timestamp": timestamp,
              "X-Signature": sign(key, timestamp, body)},
    body
  });
}
// end::send[]

// tag::check[]
export function genuine(key, headers, body, now = Date.now()) {
  const timestamp = Number(headers["x-timestamp"]);
  if (!(Math.abs(now / 1000 - timestamp) <= 300)) {
    return false;
  }
  const expected = Buffer.from(sign(key, timestamp, body));
  const received = Buffer.from(headers["x-signature"] ?? "");
  return received.length === expected.length
    && timingSafeEqual(received, expected);
}
// end::check[]

// tag::receive[]
import {readBody} from "./rpc_server.mjs";

async function receive(key, handle, request, response) {
  const finish = status => response.writeHead(status).end();
  const body = await readBody(request, 65536);
  if (body === undefined) {
    return finish(413);
  }
  if (!genuine(key, request.headers, body)) {
    return finish(401);
  }
  try {
    await handle(JSON.parse(body));  // Only now is it parsed.
  } catch {
    return finish(500);
  }
  finish(204);
}

export const receiver = (key, handle) =>
  createServer((request, response) => {
    receive(key, handle, request, response)
      .catch(() => response.destroy());
  });
// end::receive[]
