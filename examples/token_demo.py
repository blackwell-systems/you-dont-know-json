"""One token from its key to its refusals, then a key rotation."""
# tag::demo[]
import json
import time

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from security_tokens import (InvalidToken, TYPE, Verifier, claims_for,
                             load_keys, mint, strict_object)


def outcome(verifier, token):
    try:
        principal = verifier.verify(token)
        return f"{principal.subject}, {sorted(principal.scopes)}"
    except InvalidToken as error:
        return str(error)


def new_key():
    return rsa.generate_private_key(public_exponent=65537,
                                    key_size=2048)


old = new_key()
verifier = Verifier({"2026-11": old.public_key()})
token = mint(old, "2026-11", "user-a", "profile:read")
header, claims, signature = token.split(".")
print("header", strict_object(header.encode()))
print("genuine", outcome(verifier, token))
# end::demo[]
# tag::refuse[]


def signed(**changes):
    claims = {**claims_for("user-a"), **changes}
    return jwt.encode(claims, old, algorithm="RS256",
                      headers={"kid": "2026-11", "typ": TYPE})


other = "B" if signature[0] == "A" else "A"
past = int(time.time()) - 600
for name, bad in {
    "changed": f"{header}.{claims}.{other}{signature[1:]}",
    "audience": signed(aud="another-service"),
    "expired": signed(iat=past, nbf=past, exp=past + 300),
}.items():
    print(name, outcome(verifier, bad))
# end::refuse[]
# tag::rotate[]


def published(**keys):
    """What an issuer serves: public keys only."""
    return json.dumps({"keys": [
        {**RSAAlgorithm.to_jwk(key.public_key(), as_dict=True),
         "kid": kid} for kid, key in keys.items()]})


new = new_key()
fresh = mint(new, "2026-12", "user-a", "profile:read")
for step, document in {
    "before": published(**{"2026-11": old}),
    "overlap": published(**{"2026-11": old, "2026-12": new}),
    "after": published(**{"2026-12": new}),
}.items():
    verifier = Verifier(load_keys(document))
    print(f"{step}: old key: {outcome(verifier, token)}")
    print(f"{step}: new key: {outcome(verifier, fresh)}")
# end::rotate[]
