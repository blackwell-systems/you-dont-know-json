// Two forged tokens, a verifier that accepts them, and the repair.
// UNSAFE ON PURPOSE: unsafeVerify exists only to be refused in a review.
// tag::unsafe[]
import {createHmac, verify} from "node:crypto";

const decode = part => JSON.parse(Buffer.from(part, "base64url"));

export function unsafeVerify(token, publicKey) {
  const [header, claims, signature] = token.split(".");
  const signed = `${header}.${claims}`;
  let genuine = false;
  switch (decode(header).alg) {  // The sender chooses the rule.
    case "none":
      genuine = signature === "";
      break;
    case "HS256":
      genuine = signature === createHmac("sha256", publicKey)
        .update(signed).digest("base64url");
      break;
    case "RS256":
      genuine = verify("sha256", Buffer.from(signed), publicKey,
                       Buffer.from(signature, "base64url"));
  }
  if (!genuine) throw new Error("bad signature");
  return decode(claims);
}
// end::unsafe[]

// tag::forge[]
const encode = value =>
  Buffer.from(JSON.stringify(value)).toString("base64url");

export function forge(claims, publicKey) {
  const unsigned = `${encode({alg: "none"})}.${encode(claims)}.`;
  const signed = `${encode({alg: "HS256"})}.${encode(claims)}`;
  const mac = createHmac("sha256", publicKey)
    .update(signed).digest("base64url");
  return [unsigned, `${signed}.${mac}`];
}
// end::forge[]

// tag::fixed[]
export function verifyRs256(token, publicKey) {
  const [header, claims, signature] = token.split(".");
  if (decode(header).alg !== "RS256") {
    throw new Error("algorithm not allowed");
  }
  const signed = Buffer.from(`${header}.${claims}`);
  if (!verify("sha256", signed, publicKey,
              Buffer.from(signature, "base64url"))) {
    throw new Error("bad signature");
  }
  return decode(claims);
}
// end::fixed[]
