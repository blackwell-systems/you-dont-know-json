// tag::try[]
import assert from "node:assert/strict";
import {generateKeyPairSync, sign} from "node:crypto";
import test from "node:test";
import {forge, unsafeVerify, verifyRs256} from "./forged_tokens.mjs";

const {publicKey, privateKey} = generateKeyPairSync("rsa", {
  modulusLength: 2048,
  publicKeyEncoding: {type: "spki", format: "pem"},
  privateKeyEncoding: {type: "pkcs8", format: "pem"}
});

test("both forgeries need only the public key", () => {
  for (const token of forge({sub: "admin"}, publicKey)) {
    assert.deepEqual(unsafeVerify(token, publicKey), {sub: "admin"});
    assert.throws(() => verifyRs256(token, publicKey), /not allowed/);
  }
});

test("a genuine token passes both, a changed one neither", () => {
  const part = value =>
    Buffer.from(JSON.stringify(value)).toString("base64url");
  const text = sub => `${part({alg: "RS256"})}.${part({sub})}`;
  const tag = sign("sha256", Buffer.from(text("user-a")), privateKey)
    .toString("base64url");
  for (const check of [unsafeVerify, verifyRs256]) {
    check(`${text("user-a")}.${tag}`, publicKey);
    assert.throws(() => check(`${text("admin")}.${tag}`, publicKey));
  }
});
// end::try[]
