// Selected trusted-export profile: bounded framing, strict UTF-8,
// LF required, CRLF accepted, native JSON.parse member policy.

// tag::frames[]
export async function* frames(source, limit = 16384) {
  if (!Number.isSafeInteger(limit) || limit < 1) {
    throw new RangeError("invalid payload limit");
  }
  const pending = Buffer.alloc(limit + 1);
  let size = 0;
  for await (const chunk of source) {
    if (!Buffer.isBuffer(chunk)) throw new TypeError("bytes required");
    let start = 0;
    while (start < chunk.length) {
      const lf = chunk.indexOf(10, start);
      const end = lf < 0 ? chunk.length : lf;
      const n = end - start;
      if (size + n > pending.length) throw Error("oversized");
      chunk.copy(pending, size, start, end);
      size += n;
      if (lf < 0) break;
      const len = size - (pending[size - 1] === 13 ? 1 : 0);
      if (len > limit) throw Error("oversized");
      yield Buffer.from(pending.subarray(0, len));
      size = 0;
      start = lf + 1;
    }
  }
  if (size !== 0) throw Error("unterminated");
}
// end::frames[]

// tag::projection[]
export async function* project(source) {
  // ignoreBOM=true means preserve the BOM so JSON.parse rejects it.
  const decoder = new TextDecoder("utf-8", {
    fatal: true, ignoreBOM: true
  });
  for await (const payload of frames(source)) {
    if (payload.includes(13)) throw Error("interior CR");
    const row = JSON.parse(decoder.decode(payload));
    if (!row || typeof row.id !== "string" ||
        typeof row.username !== "string" ||
        typeof row.verified !== "boolean") {
      throw Error("invalid public profile");
    }
    yield Buffer.from(JSON.stringify({
      id: row.id, verified: row.verified
    }) + "\n", "utf8");
  }
}
// end::projection[]

// tag::pipeline[]
import {pipeline} from "node:stream/promises";

export async function projectStream(source, destination) {
  await pipeline(source, project, destination);
}
// end::pipeline[]
