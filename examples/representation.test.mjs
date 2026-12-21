import assert from "node:assert/strict";
import test from "node:test";
import { identifiers } from "./representation.mjs";

test("integer precision and exact string representation", () => {
    const [numeric, textual] = identifiers();
    assert.equal(numeric, 9007199254740992);
    assert.equal(textual, "9007199254740993");
    assert.equal(Number.isSafeInteger(numeric), false);
    assert.equal(BigInt(textual), 9007199254740993n);
});
