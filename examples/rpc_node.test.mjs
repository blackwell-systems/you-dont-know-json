import assert from "node:assert/strict";
import {createServer} from "node:http";
import {connect} from "node:net";
import test from "node:test";
import {callAll} from "./rpc_batch.mjs";
import {evaluate, methods, rpcServer} from "./rpc_server.mjs";
import {SocketClient} from "./rpc_socket.mjs";

const call = (method, members = {}) => ({jsonrpc: "2.0", method, ...members});

async function start(t, server) {
  await new Promise(ready => server.listen(0, "127.0.0.1", ready));
  t.after(() => { server.closeAllConnections(); server.close(); });
  return `http://127.0.0.1:${server.address().port}/rpc`;
}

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

test("identifiers: zero and null are answered, an absent one is not", async () => {
  const pings = new Map([["ping", () => undefined]]);
  for (const id of [0, "", null, "a"]) {
    assert.deepEqual(await evaluate(pings, call("ping", {id})),
                     {jsonrpc: "2.0", id, result: null});
  }
  assert.equal(await evaluate(pings, call("ping")), undefined);
  assert.equal(await evaluate(pings, call("absent")), undefined);
});

test("invalid requests", async () => {
  const bad = [null, 42, "x", {}, call("ping", {id: true}), call("ping", {id: 1.5}),
               call("ping", {params: null}), []];
  for (const request of bad) {
    const reply = await evaluate(methods, request);
    assert.equal(reply.error.code, -32600, JSON.stringify(request));
    assert.equal(reply.id, null);
  }
});

test("positional parameters are refused under their own identifier", async () => {
  const reply = await evaluate(methods, call("profile.get", {id: 1, params: ["user-a"]}));
  assert.deepEqual([reply.id, reply.error.code], [1, -32602]);
});

test("inherited names are not methods", async () => {
  for (const name of ["toString", "constructor", "__proto__"]) {
    assert.equal((await evaluate(methods, call(name, {id: 1}))).error.code, -32601);
  }
});

test("an unexpected failure keeps its details private", async () => {
  const broken = new Map([["go", () => { throw new Error("secret"); }]]);
  const reply = await evaluate(broken, call("go", {id: 1}));
  assert.deepEqual(reply.error, {code: -32603, message: "Internal error"});
});

test("one batch over HTTP", async t => {
  const url = await start(t, rpcServer(methods));
  const params = {user_id: "user-a"};
  const [profile, unknown, wrong] = await callAll(url, [
    {method: "profile.recordView", params, notify: true},
    {method: "profile.get", params},
    {method: "profile.erase", params},
    {method: "profile.get", params: {}}
  ]);
  assert.equal(profile.result.username, "alice");
  assert.equal(unknown.error.code, -32601);
  assert.equal(wrong.error.code, -32602);
  assert.deepEqual(await callAll(url, [
    {method: "profile.recordView", params, notify: true}]), []);
  await assert.rejects(callAll(url, []), /batch refused/);
});

test("HTTP edges", async t => {
  const url = await start(t, rpcServer(methods));
  const post = body => fetch(url, {
    method: "POST", body, headers: {"Content-Type": "application/json"}});
  assert.equal((await (await post("{")).json()).error.code, -32700);
  assert.equal((await fetch(url)).status, 404);
  assert.equal((await post(" ".repeat(16385))).status, 413);
  assert.equal((await post(" ".repeat(2_000_000))).status, 413);
  assert.equal((await fetch(url, {method: "POST", body: "{}"})).status, 415);
  await abandon(url);
  assert.equal((await post("[]")).status, 200);
});

test("reversed and missing replies", async t => {
  const url = await start(t, createServer(async (request, response) => {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    const [first, second] = JSON.parse(Buffer.concat(chunks));
    const reply = ({id, method}) => ({jsonrpc: "2.0", id, result: method});
    response.end(JSON.stringify([reply(second), reply(first)]));
  }));
  const calls = ["one", "two", "three"].map(method => ({method}));
  assert.deepEqual(await callAll(url, calls),
                   [{result: "one"}, {result: "two"}, {lost: true}]);
});

class FakeSocket extends EventTarget {
  sent = [];
  close() { this.dispatchEvent(new Event("close")); }
  send(text) { this.sent.push(JSON.parse(text)); }
  deliver(value) {
    this.dispatchEvent(new MessageEvent("message", {data: JSON.stringify(value)}));
  }
}

test("socket replies in reverse order, then a loss", async () => {
  const socket = new FakeSocket(), notices = [];
  const client = new SocketClient(socket, message => notices.push(message.method));
  const one = client.call("one"), two = client.call("two");
  const [first, second] = socket.sent;
  socket.deliver({jsonrpc: "2.0", method: "news"});
  socket.deliver({jsonrpc: "2.0", id: second.id, result: 2});
  socket.deliver({jsonrpc: "2.0", id: first.id, error: {code: 2002, message: "no"}});
  assert.equal(await two, 2);
  await assert.rejects(one, {code: 2002, message: "no"});
  assert.deepEqual(notices, ["news"]);
  const slow = client.call("slow", {}, 5);
  await assert.rejects(slow, /in time/);
  socket.deliver({jsonrpc: "2.0", id: socket.sent[2].id, result: "late"});
  const open = client.call("open");
  socket.dispatchEvent(new Event("close"));
  await assert.rejects(open, /closed/);
});

test("a message that is not a proper reply ends the connection", async () => {
  const bad = ["not json", "null", "[]", "{}", '{"jsonrpc":"2.0","id":"c1"}',
               '{"jsonrpc":"2.0","id":"c1","result":1,"error":{"code":1}}',
               '{"jsonrpc":"2.0","id":"c1","error":null}'];
  for (const data of bad) {
    const socket = new FakeSocket();
    const call = new SocketClient(socket).call("one");
    socket.dispatchEvent(new MessageEvent("message", {data}));
    await assert.rejects(call, /closed/, data);
  }
});
