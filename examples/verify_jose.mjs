// Verify chapter 8's access token with the package jose.
// tag::claims[]
const NAMES = ["iss", "aud", "sub", "jti",
               "iat", "nbf", "exp", "scope"];
const SCOPES = ["profile:read", "profile:write"];

const only = (object, names) =>
  Object.keys(object).sort().join() === [...names].sort().join();
const identifier = value =>
  typeof value === "string" && /^[A-Za-z0-9_-]{1,80}$/.test(value);
const canonical = part =>
  Buffer.from(part, "base64url").toString("base64url") === part;

function checkClaims(claims) {
  const {aud, sub, jti, iat, nbf, exp, scope} = claims;
  const scopes = typeof scope === "string" ? scope.split(" ") : [];
  const ok = only(claims, NAMES)
    && typeof aud === "string" && identifier(sub) && identifier(jti)
    && [iat, nbf, exp].every(t => Number.isSafeInteger(t) && t >= 0)
    && iat <= nbf && nbf < exp && exp - iat <= 300
    && scopes.length > 0 && scopes.every(s => SCOPES.includes(s))
    && new Set(scopes).size === scopes.length;
  if (!ok) throw new Error("Claims refused");
  return scopes;
}
// end::claims[]

// tag::verify[]
import {createLocalJWKSet, jwtVerify} from "jose";

export async function principal(token, keySet, revoked) {
  if (typeof token !== "string" || token.length > 8192
      || !token.split(".").every(canonical)) {
    throw new Error("Token refused");
  }
  const {payload, protectedHeader} = await jwtVerify(
    token, createLocalJWKSet(keySet), {
      algorithms: ["RS256"],
      issuer: "https://issuer.example.test",
      audience: "socialdev-profile",
      typ: "socialdev-access+jwt"
    });
  const scopes = checkClaims(payload);
  if (!only(protectedHeader, ["alg", "kid", "typ"])
      || protectedHeader.typ !== "socialdev-access+jwt"
      || !identifier(protectedHeader.kid) || revoked.has(payload.jti)) {
    throw new Error("Token refused");
  }
  return {issuer: payload.iss, subject: payload.sub, scopes,
          tokenId: payload.jti, expiresAt: payload.exp};
}
// end::verify[]

const {keys, tokens, revoked} = JSON.parse(process.argv[2]);
for (const [name, token] of Object.entries(tokens)) {
  const result = await principal(token, {keys}, new Set(revoked)).then(
    ({subject, scopes}) => JSON.stringify({subject, scopes}),
    error => error.code ?? error.message);
  console.log(name, result);
}
