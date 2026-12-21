"""One encrypted token, opened, then changed by one character."""
# tag::demo[]
from joserfc import jwe
from joserfc.errors import DecodeError
from joserfc.jwk import OctKey

key = OctKey.generate_key(256)
header = {"alg": "dir", "enc": "A256GCM"}
token = jwe.encrypt_compact(header, b'{"email":"a@example.test"}', key)
parts = token.split(".")
print("characters:", [len(part) for part in parts])
print("opened:", jwe.decrypt_compact(token, key).plaintext)

parts[3] = ("B" if parts[3][0] == "A" else "A") + parts[3][1:]
try:
    jwe.decrypt_compact(".".join(parts), key)
except DecodeError:
    print("changed: refused")
# end::demo[]
