// Loopback-only interoperability probe for the selected HTTP binding.
import assert from "node:assert/strict";

const port = Number(process.argv[2]);
assert.ok(Number.isInteger(port) && port > 0 && port <= 65535);
const url = `http://127.0.0.1:${port}/rpc`;
// tag::exchange[]
async function exchange(message) {
  const response = await fetch(url, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(message),
    signal: AbortSignal.timeout(3000)
  });
  if (response.status === 204) {
    assert.equal(await response.text(), "");
    return undefined;
  }
  assert.equal(response.status, 200);
  return await response.json();
}
// end::exchange[]

// tag::calls[]
const notification = {
  jsonrpc: "2.0", method: "profile.recordView", params: ["user-a"]
};
assert.equal(await exchange(notification), undefined);
const requests = [
  {jsonrpc: "2.0", method: "profile.get",
    params: ["user-a"], id: "a"},
  {jsonrpc: "2.0", method: "profile.getBio",
    params: ["user-a"], id: "b"}
];
const replies = await exchange(requests);
assert.equal(replies.length, 2);
const byID = new Map(replies.map(reply => [reply.id, reply]));
assert.equal(byID.get("a").result.views, 1);
assert.ok(Object.hasOwn(byID.get("b"), "result"));
assert.equal(byID.get("b").result, null);
// end::calls[]
