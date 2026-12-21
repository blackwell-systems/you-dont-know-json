import assert from "node:assert/strict";
import {createHmac} from "node:crypto";
import {connect} from "node:net";
import test from "node:test";
import {genuine, receiver, send} from "./webhook.mjs";

const KEY = "shared-secret-for-this-test";
const BODY = '{"delivery": "d-1", "amount": 1.0}';

async function abandon(url) {
  const {port} = new URL(url);
  const socket = connect(port, "127.0.0.1");
  await new Promise(ready => socket.on("connect", ready));
  socket.write("POST /rpc HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
    + "Content-Length: 100\r\n\r\n{ab");
  await new Promise(done => setTimeout(done, 50));
  socket.destroy();
  await new Promise(done => setTimeout(done, 50));
}

async function start(t, handle) {
  const seen = [];
  const server = receiver(KEY, handle ?? (value => { seen.push(value); }));
  await new Promise(ready => server.listen(0, "127.0.0.1", ready));
  t.after(() => { server.closeAllConnections(); server.close(); });
  return {seen, url: `http://127.0.0.1:${server.address().port}/`};
}

test("a genuine message is handled", async t => {
  const {seen, url} = await start(t);
  assert.equal((await send(url, KEY, BODY)).status, 204);
  assert.deepEqual(seen, [{delivery: "d-1", amount: 1}]);
});

test("another key, a changed body and an old message are refused", async t => {
  const {seen, url} = await start(t);
  assert.equal((await send(url, "wrong", BODY)).status, 401);
  assert.equal((await send(url, KEY, BODY, Date.now() - 400_000)).status, 401);
  assert.equal((await fetch(url, {method: "POST", body: BODY})).status, 401);
  assert.deepEqual(seen, []);
});

test("serializing again breaks the signature", () => {
  const tag = createHmac("sha256", KEY).update(`1000.${BODY}`).digest("hex");
  const headers = {"x-timestamp": "1000", "x-signature": tag};
  assert.equal(genuine(KEY, headers, BODY, 1_000_000), true);
  const again = JSON.stringify(JSON.parse(BODY));
  assert.equal(again, '{"delivery":"d-1","amount":1}');
  assert.equal(genuine(KEY, headers, again, 1_000_000), false);
});

test("a short signature is refused and does not throw", () => {
  assert.equal(genuine(KEY, {"x-timestamp": "1000", "x-signature": "00"},
                       BODY, 1_000_000), false);
});

test("too large a body is refused", async t => {
  const {seen, url} = await start(t);
  assert.equal((await send(url, KEY, " ".repeat(65_537))).status, 413);
  assert.equal((await send(url, KEY, " ".repeat(2_000_000))).status, 413);
  assert.deepEqual(seen, []);
});

test("a dropped connection does not stop the receiver", async t => {
  const {url} = await start(t);
  await abandon(url);
  assert.equal((await send(url, KEY, BODY)).status, 204);
});

test("a failed effect asks the sender to try again", async t => {
  const {url} = await start(t, () => { throw new Error("database down"); });
  assert.equal((await send(url, KEY, BODY)).status, 500);
  assert.equal((await send(url, KEY, "not json")).status, 500);
});
