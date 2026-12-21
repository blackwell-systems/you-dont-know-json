"""The secret and the hash of an authorization code exchange (RFC 7636)."""
import base64
import hashlib
import secrets


# tag::pkce[]
def encoded(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def new_verifier():
    return encoded(secrets.token_bytes(32))


def challenge(verifier):
    return encoded(hashlib.sha256(verifier.encode("ascii")).digest())
# end::pkce[]
