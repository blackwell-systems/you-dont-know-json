import assert from "node:assert/strict";
import {createServer} from "node:http";
import test from "node:test";
import {responseRecords} from "./jsonl_response.mjs";

async function serving(t, handler) {
  const server = createServer(handler);
  await new Promise(ready => server.listen(0, "127.0.0.1", ready));
  t.after(() => server.close());
  return fetch(`http://127.0.0.1:${server.address().port}/`);
}

async function collect(response, limit) {
  const seen = [];
  try {
    for await (const value of responseRecords(response, limit)) {
      seen.push(value);
    }
  } catch (error) {
    return {seen, error: String(error)};
  }
  return {seen};
}

test("a record is delivered before the response ends", async t => {
  let finish;
  const response = await serving(t, (_, reply) => {
    reply.write('{"id":"user-a"}\n{"id":');
    finish = () => reply.end('"user-b"}\n');
  });
  const rows = responseRecords(response);
  assert.deepEqual((await rows.next()).value, {id: "user-a"});
  finish();
  assert.deepEqual((await rows.next()).value, {id: "user-b"});
  assert.equal((await rows.next()).done, true);
});

test("a character may be split between chunks", async () => {
  const bytes = new TextEncoder().encode('{"bio":"é😀"}\n');
  const body = ReadableStream.from(Array.from(bytes, x => Uint8Array.of(x)));
  assert.deepEqual(await collect(new Response(body)), {seen: [{bio: "é😀"}]});
});

test("a response that ends inside a record", async () => {
  const result = await collect(new Response('{"id":1}\n{"id":2}'));
  assert.deepEqual(result.seen, [{id: 1}]);
  assert.match(result.error, /ended inside a record/);
});

test("a lost connection is an error after the good records", async t => {
  const response = await serving(t, (_, reply) => {
    reply.write('{"id":1}\n', () => setTimeout(() => reply.destroy(), 50));
  });
  const result = await collect(response);
  assert.deepEqual(result.seen, [{id: 1}]);
  assert.match(result.error, /terminated/);
});

test("leaving the loop stops the download", async t => {
  let closed;
  const gone = new Promise(done => { closed = done; });
  const response = await serving(t, (_, reply) => {
    reply.on("close", closed);
    reply.write('{"id":1}\n');
  });
  for await (const value of responseRecords(response)) {
    assert.deepEqual(value, {id: 1});
    break;
  }
  await gone;
});

test("a record without an end is refused", async () => {
  const result = await collect(new Response("1".repeat(50)), 20);
  assert.match(result.error, /too long/);
  const whole = await collect(new Response("1".repeat(50) + "\n"), 20);
  assert.match(whole.error, /too long/);
});
