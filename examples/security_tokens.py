"""Closed, local SocialDev token profile. Not an OAuth server or generic JOSE verifier."""
import base64
import binascii
import json
import re
import secrets
import time
from dataclasses import dataclass

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from rpc_protocol import Dispatcher, RPCError, unique_members

# tag::setup[]
ISSUER = "https://issuer.example.test"
AUDIENCE = "socialdev-profile"
TYPE = "socialdev-access+jwt"
MAX_BYTES = 8192
MAX_LIFETIME = 300
SCOPES = frozenset(("profile:read", "profile:write"))
REQUIRED = ["iss", "aud", "sub", "jti", "iat", "nbf", "exp", "scope"]


class InvalidToken(ValueError):
    pass


def fail():
    raise InvalidToken("Token rejected")


def identifier(value):
    return (isinstance(value, str)
            and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value) is not None)
# end::setup[]


# tag::open[]
def decode_segment(segment):
    if not re.fullmatch(rb"[A-Za-z0-9_-]+", segment):
        fail()
    decoded = base64.b64decode(
        segment + b"=" * (-len(segment) % 4),
        altchars=b"-_", validate=True)
    if base64.urlsafe_b64encode(decoded).rstrip(b"=") != segment:
        fail()
    return decoded


def strict_object(segment):
    value = json.loads(decode_segment(segment).decode("utf-8"),
                       object_pairs_hook=unique_members,
                       parse_constant=lambda _: fail())
    if type(value) is not dict:
        fail()
    return value
# end::open[]


# tag::profile-shape[]
def check_claims(claims):
    if set(claims) != set(REQUIRED):
        fail()
    if claims["iss"] != ISSUER or claims["aud"] != AUDIENCE:
        fail()
    if not all(identifier(claims[k]) for k in ("sub", "jti")):
        fail()
    if any(type(claims[k]) is not int
           or not 0 <= claims[k] <= 2**53 - 1
           for k in ("iat", "nbf", "exp")):
        fail()
    iat, nbf, exp = (claims[k] for k in ("iat", "nbf", "exp"))
    if not iat <= nbf < exp or exp - iat > MAX_LIFETIME:
        fail()
    if type(claims["scope"]) is not str:
        fail()
    scopes = claims["scope"].split(" ")
    if not set(scopes) <= SCOPES or len(set(scopes)) != len(scopes):
        fail()
    return frozenset(scopes)
# end::profile-shape[]


# tag::principal[]
@dataclass(frozen=True)
class Principal:
    issuer: str
    subject: str
    scopes: frozenset
    token_id: str
    expires_at: int
# end::principal[]


# tag::verifier[]
class Verifier:
    def __init__(self, keys):
        self.keys = dict(keys)
        for kid, key in self.keys.items():
            if (not identifier(kid)
                    or not isinstance(key, rsa.RSAPublicKey)
                    or key.key_size < 2048):
                raise ValueError("Invalid trusted key configuration")
    # end::verifier[]

    # tag::token-preflight[]
    def preflight(self, token):
        if type(token) is not str or len(token) > MAX_BYTES:
            fail()
        encoded = token.encode("ascii")
        parts = encoded.split(b".")
        if len(parts) != 3:
            fail()
        header, claims = map(strict_object, parts[:2])
        decode_segment(parts[2])
        if (set(header) != {"alg", "kid", "typ"}
                or header["alg"] != "RS256"
                or header["typ"] != TYPE
                or not identifier(header["kid"])):
            fail()
        key = self.keys.get(header["kid"])
        if key is None:
            fail()
        check_claims(claims)
        return key, claims
    # end::token-preflight[]

    # tag::token-verify[]
    def verify(self, token, revoked=frozenset()):
        try:
            key, parsed = self.preflight(token)
            verified = jwt.decode(
                token, key, algorithms=["RS256"],
                issuer=ISSUER, audience=AUDIENCE, leeway=0,
                options={"require": REQUIRED, "strict_aud": True})
            scopes = check_claims(verified)
            if verified != parsed or verified["jti"] in revoked:
                fail()
            return Principal(verified["iss"], verified["sub"],
                             scopes, verified["jti"], verified["exp"])
        except (jwt.InvalidTokenError, ValueError, TypeError,
                OverflowError, RecursionError, binascii.Error):
            raise InvalidToken("Token rejected") from None
    # end::token-verify[]


# tag::claims[]
def claims_for(subject="user-a", scope="profile:read", now=None):
    now = int(time.time()) if now is None else now
    return {"iss": ISSUER, "aud": AUDIENCE, "sub": subject,
            "iat": now, "nbf": now, "exp": now + MAX_LIFETIME,
            "scope": scope, "jti": secrets.token_hex(16)}
# end::claims[]


# tag::token-issue[]
def mint(private_key, kid, subject, scope):
    claims = claims_for(subject, scope)
    check_claims(claims)
    return jwt.encode(claims, private_key, algorithm="RS256",
                      headers={"kid": kid, "typ": TYPE})
# end::token-issue[]


# tag::load-keys[]
def load_keys(text):
    """Turn a published key set into the map that Verifier needs."""
    keys = {}
    for item in json.loads(text)["keys"]:
        if item.get("kty") != "RSA" or "d" in item:
            raise ValueError("Public RSA keys only")
        if item["kid"] in keys:
            raise ValueError("Repeated key identifier")
        keys[item["kid"]] = jwt.PyJWK(item, "RS256").key
    return keys
# end::load-keys[]


# tag::secured-dispatch[]
def secured_dispatcher(service, principal):
    def read(user_id):
        if "profile:read" not in principal.scopes:
            raise RPCError(2001, "Forbidden")
        return service.get(user_id)

    def update(user_id, bio, expected_revision, operation_key):
        if ("profile:write" not in principal.scopes
                or principal.subject != user_id):
            raise RPCError(2001, "Forbidden")
        return service.update(principal.subject, user_id, bio,
                              expected_revision, operation_key)

    return Dispatcher({"profile.get": read,
                       "profile.updateBio": update})
# end::secured-dispatch[]
