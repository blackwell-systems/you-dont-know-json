"""AEAD primitive and representation observations, not JOSE construction."""
import json
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


# tag::aead-specimen[]
def aad_roundtrip():
    key = AESGCM.generate_key(bit_length=256)
    cipher = AESGCM(key)
    nonce = os.urandom(12)
    aad = b"socialdev-demo:v1"
    plaintext = b'{"bio":"Hello"}'
    ciphertext_and_tag = cipher.encrypt(nonce, plaintext, aad)
    return cipher, nonce, aad, ciphertext_and_tag


def open_box(cipher, nonce, aad, ciphertext_and_tag):
    # InvalidTag means that no byte of the result can be used.
    return cipher.decrypt(nonce, ciphertext_and_tag, aad)
# end::aead-specimen[]


# tag::not-jcs[]
def sorted_python():
    value = {"numbers": [1.0, -0.0, 1e-7]}
    return json.dumps(value, sort_keys=True, separators=(",", ":"))
# end::not-jcs[]
