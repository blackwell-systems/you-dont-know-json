import assert from "node:assert/strict";
import test from "node:test";
import { identifiers } from "./representation.mjs";

test("the table of valid and invalid texts", () => {
    for (const text of ["42", "-0.25e+2", String.raw`"\"\\\/\b\f\n\r\t\u0041"`]) {
        JSON.parse(text);
    }
    for (const text of ["01", "+1", "NaN", "True", "[1,]", "{}{}", '{"a": 1,}', "{a: 1}",
                        "{'a': 1}", ".5", "5.", String.raw`"\x41"`, "undefined", '"\t"']) {
        assert.throws(() => JSON.parse(text), SyntaxError, text);
    }
});

test("integer precision and exact string representation", () => {
    const [numeric, textual] = identifiers();
    assert.equal(numeric, 9007199254740992);
    assert.equal(textual, "9007199254740993");
    assert.equal(Number.isSafeInteger(numeric), false);
    assert.equal(BigInt(textual), 9007199254740993n);
});
