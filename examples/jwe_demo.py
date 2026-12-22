"""One encrypted token, opened, then changed by one character."""
# tag::demo[]
from joserfc import jwe
from joserfc.errors import DecodeError
from joserfc.jwk import OctKey

ALLOWED = ["dir", "A256GCM"]
key = OctKey.generate_key(256)
header = {"alg": "dir", "enc": "A256GCM"}
token = jwe.encrypt_compact(header, b'{"email":"a@example.test"}', key,
                            algorithms=ALLOWED)
parts = token.split(".")
print("characters:", [len(part) for part in parts])
opened = jwe.decrypt_compact(token, key, algorithms=ALLOWED)
print("opened:", opened.plaintext)

parts[3] = ("B" if parts[3][0] == "A" else "A") + parts[3][1:]
try:
    jwe.decrypt_compact(".".join(parts), key, algorithms=ALLOWED)
except DecodeError:
    print("changed: refused")
# end::demo[]

from joserfc.errors import JoseError  # noqa: E402

# The key fits these too, but the list does not permit them.
for other in ({"alg": "A256KW", "enc": "A128CBC-HS256"}, {**header, "zip": "DEF"}):
    foreign = jwe.encrypt_compact(other, b"{}", key, algorithms=[*other.values()])
    try:
        jwe.decrypt_compact(foreign, key, algorithms=ALLOWED)
    except JoseError as error:
        assert error.error == "unsupported_algorithm", error
    else:
        raise AssertionError(other)
