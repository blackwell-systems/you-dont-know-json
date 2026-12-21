import test from "node:test";
import assert from "node:assert/strict";

test("ECMAScript number serialization differs from Python", () => {
  assert.equal(JSON.stringify({numbers:[1.0, -0.0, 1e-7]}),
               '{"numbers":[1,0,1e-7]}');
});

test("UTF-16 code unit ordering is not code point ordering", () => {
  assert.deepEqual(["\uE000", "\u{1F600}"].sort(),
                   ["\u{1F600}", "\uE000"]);
});
