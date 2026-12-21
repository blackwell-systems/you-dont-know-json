"""Fixed specimen construction, not a general BSON serializer."""
import struct

# tag::int32-specimen[]
# {"n": 7}, explicitly selecting the BSON int32 type.
element = b"\x10n\x00" + struct.pack("<i", 7)
int32_doc = struct.pack("<i", 5 + len(element)) + element + b"\x00"
# end::int32-specimen[]

# The same mathematical value represented as BSON int64.
element64 = b"\x12n\x00" + struct.pack("<q", 7)
int64_doc = struct.pack("<i", 5 + len(element64)) + element64 + b"\x00"

# tag::binary-specimen[]
# {"b": <three bytes>}, generic binary subtype 0.
payload = bytes.fromhex("00 ff 01")
binary_element = (
    b"\x05b\x00" + struct.pack("<i", len(payload))
    + b"\x00" + payload
)
binary_doc = (
    struct.pack("<i", 5 + len(binary_element))
    + binary_element + b"\x00"
)
# end::binary-specimen[]


def inspect():
    for name, doc in (("int32", int32_doc), ("int64", int64_doc),
                      ("binary", binary_doc)):
        print(name, len(doc), doc.hex(" "))
    print("compact JSON", len(b'{"n":7}'))


if __name__ == "__main__":
    inspect()
