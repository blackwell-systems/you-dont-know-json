import assert from "node:assert/strict";
import test from "node:test";
import {defaults, file, overlay} from "./merge_settings.mjs";

test("untouched settings keep their values, and null is a value", () => {
  assert.deepEqual(overlay(defaults, file), {
    server: {port: 9090, timeout_ms: 1000}, log: {level: "info", note: null}});
  assert.equal(defaults.server.port, 8080);
  assert.equal(overlay(defaults, {server: {port: 0}}).server.port, 0);
});

test("unknown names and changed shapes are refused", () => {
  for (const text of ['{"sever":{}}', '{"server":7}', '{"server":null}',
                      '{"__proto__":{"admin":true}}', '{"toString":1}']) {
    assert.throws(() => overlay(defaults, JSON.parse(text)), /unknown setting|must be a group/);
  }
  assert.equal({}.admin, undefined);
});

// tag::race[]
async function job(settings) {
  const {concurrency} = settings.worker;
  await null;  // Any await lets other code run.
  return [concurrency, settings.worker.max_pending];
}

test("a change in place mixes two configurations", async () => {
  const settings = {worker: {concurrency: 4, max_pending: 8}};
  const mixed = job(settings);
  Object.assign(settings.worker, {concurrency: 12, max_pending: 16});
  assert.deepEqual(await mixed, [4, 16]);

  let active = {worker: {concurrency: 4, max_pending: 8}};
  const whole = job(active);
  active = {worker: {concurrency: 12, max_pending: 16}};
  assert.deepEqual(await whole, [4, 8]);
});
// end::race[]
