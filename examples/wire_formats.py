"""Small, explicit experiments with wire values, not production codecs."""
import base64
import gzip
import json
import math
import msgpack
import zstandard

# tag::profile[]
PROFILE = {"id": "user-a", "username": "alice", "verified": True}
# end::profile[]
# Independent literal CBOR and Protobuf specimens, decoded in separate QA.
CBOR_PROFILE = bytes.fromhex(
    "a3 62 69 64 66 75 73 65 72 2d 61"
    " 68 75 73 65 72 6e 61 6d 65 65 61 6c 69 63 65"
    " 68 76 65 72 69 66 69 65 64 f5"
)
PROTO_PROFILE = bytes.fromhex(
    "0a 06 75 73 65 72 2d 61 12 05 61 6c 69 63 65 18 01"
)

# tag::pack[]
def json_bytes(value):
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def pack(value):
    return msgpack.packb(value, use_bin_type=True)
# end::pack[]


# tag::map-policy[]
def unique_text_map(pairs):
    result = {}
    for key, value in pairs:
        if not isinstance(key, str) or key in result:
            raise ValueError("invalid or repeated map key")
        result[key] = value
    return result


def unpack(data):
    if len(data) > 65536:
        raise ValueError("message too large")
    return msgpack.unpackb(
        data, raw=False, strict_map_key=True,
        object_pairs_hook=unique_text_map,
        max_str_len=8192, max_bin_len=8192,
        max_array_len=1024, max_map_len=128, max_ext_len=64,
    )
# end::map-policy[]


# tag::extension[]
def temperature(value):
    if type(value) is not int or not -1000 <= value <= 2000:
        raise ValueError("tenths of degree outside demo range")
    return msgpack.ExtType(42, value.to_bytes(2, "big", signed=True))


def decode_extension(code, data):
    if code != 42 or len(data) != 2:
        raise ValueError("unsupported extension")
    value = int.from_bytes(data, "big", signed=True)
    if not -1000 <= value <= 2000:
        raise ValueError("temperature outside demo range")
    return value
# end::extension[]


# tag::profile-policy[]
def json_profile(value):
    if type(value) is dict:
        return all(type(k) is str and json_profile(v)
                   for k, v in value.items())
    if type(value) is list:
        return all(json_profile(v) for v in value)
    if type(value) is int:
        return -(2**53-1) <= value <= 2**53-1
    if type(value) is float:
        return math.isfinite(value)
    return value is None or type(value) in (bool, str)
# end::profile-policy[]


# tag::byte-mapping[]
def json_attachment(payload):
    return json_bytes({
        "attachment": base64.b64encode(payload).decode("ascii")
    })


def msgpack_attachment(payload):
    return pack({"attachment": payload})
# end::byte-mapping[]


# tag::http-variant[]
def response_variant(value, media_type, coding):
    if not json_profile(value):
        raise ValueError("value outside shared profile")
    if media_type == "application/json":
        body = json_bytes(value)
    elif media_type == "application/vnd.msgpack":
        body = pack(value)
    else:
        raise ValueError("unsupported media type")

    headers = {"Content-Type": media_type,
               "Vary": "Accept, Accept-Encoding"}
    if coding == "gzip":
        body = gzip.compress(body, compresslevel=6, mtime=0)
        headers["Content-Encoding"] = "gzip"
    elif coding != "identity":
        raise ValueError("unsupported content coding")
    headers["Content-Length"] = str(len(body))
    return headers, body
# end::http-variant[]


# tag::dataset[]
def dataset(n):
    # Deterministic fictional records, not an acquired dataset.
    return [
        {"id": f"user-{i:06d}", "username": f"member-{i:06d}",
         "verified": i % 3 == 0,
         "skills": ["Go", "Python"] if i % 2 else ["Go"],
         "bio": "Distributed systems developer" if i % 5 else None}
        for i in range(n)
    ]
# end::dataset[]


# tag::measure[]
def sizes(value):
    encoded = {"JSON": json_bytes(value), "MessagePack": pack(value)}
    return {
        name: (
            len(raw),
            len(gzip.compress(raw, compresslevel=6, mtime=0)),
            len(zstandard.ZstdCompressor(level=3).compress(raw)),
        )
        for name, raw in encoded.items()
    }
# end::measure[]


# tag::stream[]
def consume_chunks(chunks):
    decoder = msgpack.Unpacker(
        raw=False, strict_map_key=True,
        object_pairs_hook=unique_text_map,
        max_buffer_size=65536, max_str_len=8192,
        max_bin_len=8192, max_array_len=1024, max_map_len=128,
    )
    for chunk in chunks:
        decoder.feed(chunk)
        yield from decoder
# end::stream[]


# Explicit stream framing; consumes exactly one message and identifies
# clean EOF vs truncation. Reader must implement blocking read semantics.
# tag::framing[]
def read_exact(stream, size):
    parts = bytearray()
    while len(parts) < size:
        chunk = stream.read(size - len(parts))
        if not chunk:
            raise EOFError("truncated frame")
        parts.extend(chunk)
    return bytes(parts)


def read_frame(stream):
    first = stream.read(1)
    if first == b"":
        return False, None
    header = first + read_exact(stream, 3)
    size = int.from_bytes(header, "big")
    if not 1 <= size <= 65536:
        raise ValueError("invalid frame size")
    return True, unpack(read_exact(stream, size))
# end::framing[]


# tag::write-frame[]
def frame(value):
    data = pack(value)
    if not 1 <= len(data) <= 65536:
        raise ValueError("invalid frame size")
    return len(data).to_bytes(4, "big") + data
# end::write-frame[]


# tag::varint[]
def uint_varint(value):
    if type(value) is not int or not 0 <= value < 2**64:
        raise ValueError("not a uint64")
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    return bytes(result)
# end::varint[]


def main():
    for name, data in (("JSON", json_bytes(PROFILE)),
                       ("MessagePack", pack(PROFILE)),
                       ("CBOR specimen", CBOR_PROFILE),
                       ("Protobuf specimen", PROTO_PROFILE)):
        print(name, len(data), data.hex(" "))
    print("extension", pack(temperature(-25)).hex(" "))
    print("varint 300", uint_varint(300).hex(" "))
    for label, value in (("one", PROFILE), ("1000", dataset(1000)),
                         ("10000", dataset(10000))):
        print(label, sizes(value))
    payload = bytes(range(256)) * 4
    print("1024 bytes", len(json_attachment(payload)),
          len(msgpack_attachment(payload)))


if __name__ == "__main__":
    main()
