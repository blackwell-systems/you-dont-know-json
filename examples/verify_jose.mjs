// Verify chapter 8's access token with the package jose.
// tag::verify[]
import {createLocalJWKSet, jwtVerify} from "jose";

export async function principal(token, keySet) {
  const {payload} = await jwtVerify(
    token, createLocalJWKSet(keySet), {
      algorithms: ["RS256"],
      issuer: "https://issuer.example.test",
      audience: "socialdev-profile",
      typ: "socialdev-access+jwt",
      requiredClaims: ["sub", "exp", "nbf", "scope"],
      maxTokenAge: "5 minutes"
    });
  return {subject: payload.sub, scopes: payload.scope.split(" ")};
}
// end::verify[]

const {keys, tokens} = JSON.parse(process.argv[2]);
for (const [name, token] of Object.entries(tokens)) {
  const result = await principal(token, {keys}).then(
    JSON.stringify, error => error.code);
  console.log(name, result);
}
