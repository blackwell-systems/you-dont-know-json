import assert from "node:assert/strict";
import {Readable, Writable} from "node:stream";
import {test} from "node:test";
import {frames, projectStream} from "./jsonl_stream.mjs";

const row = JSON.stringify({id:"user-a",username:"é",verified:true});
const wire = Buffer.from(row + "\r\n" + row + "\n");
const fragments = buf => Array.from(buf, x => Buffer.from([x]));

function sink(parts, delay = 0) {
  return new Writable({
    highWaterMark: 1,
    write(chunk, _, done) {
      parts.push(Buffer.from(chunk));
      setTimeout(done, delay);
    }
  });
}

test("byte-fragmented CRLF and UTF-8 through slow writable", async () => {
  const parts = [];
  await projectStream(Readable.from(fragments(wire)), sink(parts, 2));
  assert.equal(Buffer.concat(parts).toString(),
    '{"id":"user-a","verified":true}\n'.repeat(2));
});

test("independently owned frames", async () => {
  const result = [];
  for await (const line of frames(Readable.from([
    Buffer.from("1\n2\n3\r\n")
  ]), 1)) result.push(line);
  assert.deepEqual(result.map(x => x.toString()), ["1","2","3"]);
});

test("reject oversized and incomplete frame", async () => {
  for (const [input, error] of [["123\n", /oversized/],
                                 ["1", /unterminated/]]) {
    await assert.rejects(async () => {
      for await (const _ of frames(Readable.from([
        Buffer.from(input)
      ]), 1)) {}
    }, error);
  }
});

test("invalid UTF-8 and BOM are rejected", async () => {
  for (const input of [Buffer.from([255,10]), Buffer.from("\uFEFF"+row+"\n")]) {
    await assert.rejects(projectStream(Readable.from([input]), sink([])));
  }
});

test("sink failure propagates and stream is destroyed", async () => {
  const source = Readable.from([wire]);
  const dest = new Writable({
    write(_, __, done) { done(Error("sink failed")); }
  });
  await assert.rejects(projectStream(source, dest), /sink failed/);
  assert.equal(dest.destroyed, true);
});

test("bad record following valid prefix is a failure, not silent EOF", async () => {
  const input = Buffer.from(row+"\n"+"{\n");
  const parts = [];
  await assert.rejects(projectStream(Readable.from([input]), sink(parts)));
  // A prefix can be emitted before the rejection. It is not a complete export.
  assert.ok(parts.length <= 1);
});
