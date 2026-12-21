"""Check a signed webhook over the bytes that arrived."""
import hashlib
import hmac
import json


# tag::receive[]
def sign(key, timestamp, body):
    signed = str(timestamp).encode("ascii") + b"." + body
    return hmac.new(key, signed, hashlib.sha256).hexdigest()


def receive(key, timestamp, body, signature, now, tolerance=300):
    if abs(now - timestamp) > tolerance:
        raise ValueError("timestamp outside the allowed window")
    expected = sign(key, timestamp, body).encode()
    if not hmac.compare_digest(expected, signature.encode()):
        raise ValueError("signature does not match")
    return json.loads(body)
# end::receive[]
