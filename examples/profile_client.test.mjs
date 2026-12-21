// tag::consumer-test[]
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createServer} from "node:http";
import test from "node:test";
import {fetchUsername} from "./profile_client.mjs";

const file = new URL("profile-contract.json", import.meta.url);
const [found, missing] = JSON.parse(await readFile(file)).interactions;

async function answering(t, {request: expected, response: reply}) {
  const server = createServer((request, response) => {
    const agreed = request.method === expected.method
      && request.url === expected.path;
    response.writeHead(agreed ? reply.status : 500);
    response.end(JSON.stringify(reply.body));
  });
  await new Promise(ready => server.listen(0, "127.0.0.1", ready));
  t.after(() => server.close());
  return `http://127.0.0.1:${server.address().port}`;
}

test(found.name, async t => {
  const base = await answering(t, found);
  assert.equal(await fetchUsername(base, "user-a"), "alice");
});

test(missing.name, async t => {
  const base = await answering(t, missing);
  assert.equal(await fetchUsername(base, "user-z"), undefined);
});
// end::consumer-test[]

test("an extra member is ignored", async t => {
  const body = {...found.response.body, city: "Lisbon"};
  const base = await answering(t, {...found, response: {status: 200, body}});
  assert.equal(await fetchUsername(base, "user-a"), "alice");
});

test("a moved username is reported", async t => {
  const body = {id: "user-a", account: {name: "alice"}};
  const base = await answering(t, {...found, response: {status: 200, body}});
  await assert.rejects(fetchUsername(base, "user-a"), /lacks what/);
});
