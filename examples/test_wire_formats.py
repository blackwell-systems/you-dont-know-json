import gzip
import io
import json
import struct
import unittest

import msgpack
import zstandard

from wire_formats import (
    PROFILE, CBOR_PROFILE, PROTO_PROFILE,
    pack, unpack, json_bytes, temperature, decode_extension,
    json_profile, dataset, sizes, json_attachment, msgpack_attachment,
    consume_chunks, frame, read_frame, uint_varint, response_variant,
)


class WireTests(unittest.TestCase):
    def test_profile_values(self):
        self.assertEqual(json.loads(json_bytes(PROFILE)), PROFILE)
        self.assertEqual(unpack(pack(PROFILE)), PROFILE)

    def test_msgpack_golden(self):
        self.assertEqual(pack(PROFILE), bytes.fromhex(
            "83 a2 69 64 a6 75 73 65 72 2d 61"
            " a8 75 73 65 72 6e 61 6d 65 a5 61 6c 69 63 65"
            " a8 76 65 72 69 66 69 65 64 c3"
        ))

    def test_scalar_boundary(self):
        for n, h in [(127, "7f"), (128, "cc80"), (256, "cd0100"),
                     (-32, "e0"), (-33, "d0df"), (1000, "cd03e8")]:
            self.assertEqual(pack(n).hex(), h)
            self.assertEqual(unpack(bytes.fromhex(h)), n)

    def test_messagepack_integer_domain(self):
        for value in (-2**63, 2**64-1):
            self.assertEqual(unpack(pack(value)), value)
        for value in (-2**63-1, 2**64):
            with self.assertRaises(OverflowError):
                pack(value)

    def test_messagepack_float_width(self):
        whole = msgpack.packb(0.1)
        narrowed = msgpack.packb(0.1, use_single_float=True)
        self.assertEqual(whole.hex(), "cb3fb999999999999a")
        self.assertEqual(narrowed.hex(), "ca3dcccccd")
        self.assertEqual(unpack(whole), 0.1)
        self.assertNotEqual(unpack(narrowed), 0.1)

    def test_map_key_policy(self):
        for raw in ("82 a1 6e 01 a1 6e 02", "81 01 a1 78",
                    "81 c4 01 6e 01"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                unpack(bytes.fromhex(raw))

    def test_single_item_rejects_tail_and_truncation(self):
        with self.assertRaises(msgpack.ExtraData):
            unpack(pack(PROFILE) + pack(None))
        with self.assertRaises(ValueError):
            unpack(pack(PROFILE)[:-1])

    def test_message_limits(self):
        with self.assertRaises(ValueError):
            unpack(b"x" * 65537)
        with self.assertRaises(ValueError):
            unpack(pack("a" * 8193))

    def test_extended_values(self):
        encoded = pack(temperature(-25))
        self.assertEqual(encoded.hex(), "d52affe7")
        self.assertEqual(msgpack.unpackb(
            encoded, ext_hook=decode_extension), -25)
        for code, data in [(41, b"xx"), (42, b"x"),
                           (42, b"\x7f\xff")]:
            with self.subTest(code=code, data=data), self.assertRaises(ValueError):
                decode_extension(code, data)
        with self.assertRaises(ValueError):
            temperature(True)

    def test_msgpack_timestamp(self):
        original = msgpack.Timestamp(1, 0)
        raw = pack(original)
        self.assertEqual(raw.hex(), "d6ff00000001")
        self.assertEqual(msgpack.unpackb(raw, timestamp=0), original)

    def test_profile_policy(self):
        for value in (b"x", {3: "a"}, {"x": 2**53}, float("inf"),
                      msgpack.ExtType(1, b"x"), float("nan")):
            self.assertFalse(json_profile(value))
        self.assertTrue(json_profile(PROFILE))
        self.assertTrue(json_profile({"n": 2**53 - 1}))
        self.assertTrue(json_profile({"n": 0.5}))

    def test_byte_mapping(self):
        import base64
        data = bytes(range(256)) * 4
        self.assertEqual(base64.b64decode(
            json.loads(json_attachment(data))["attachment"], validate=True
        ), data)
        self.assertEqual(unpack(msgpack_attachment(data))["attachment"], data)
        # Chapter 5 states both sizes.
        self.assertEqual(len(json_attachment(data)), 1385)
        self.assertEqual(len(msgpack_attachment(data)), 1039)

    def test_compression_keeps_original_bytes(self):
        values = [PROFILE, dataset(1000), dataset(10000)]
        for value in values:
            for raw in (json_bytes(value), pack(value)):
                self.assertEqual(gzip.decompress(
                    gzip.compress(raw, compresslevel=6, mtime=0)), raw)
                self.assertEqual(zstandard.ZstdDecompressor().decompress(
                    zstandard.ZstdCompressor(level=3).compress(raw)), raw)

    def test_sizes_are_recomputed(self):
        value = dataset(1000)
        self.assertEqual(sizes(value)["JSON"][0], len(json_bytes(value)))
        self.assertEqual(sizes(value)["MessagePack"][0], len(pack(value)))

    def test_chunking_and_partial_tail(self):
        raw = pack(PROFILE) + pack([1, 2, 3])
        self.assertEqual(list(consume_chunks(
            [raw[i:i+1] for i in range(len(raw))]
        )), [PROFILE, [1, 2, 3]])
        self.assertEqual(list(consume_chunks([raw[:-1]])), [PROFILE])

    def test_explicit_frame_and_null(self):
        stream = io.BytesIO(frame(PROFILE) + frame(None))
        self.assertEqual(read_frame(stream), (True, PROFILE))
        self.assertEqual(read_frame(stream), (True, None))
        self.assertEqual(read_frame(stream), (False, None))

    def test_truncated_frame(self):
        raw = frame(PROFILE)
        for n in (1, 3, 4, len(raw)-1):
            with self.subTest(n=n), self.assertRaises(EOFError):
                read_frame(io.BytesIO(raw[:n]))

    def test_frame_limit_before_payload(self):
        for length in (0, 65537):
            stream = io.BytesIO(length.to_bytes(4, "big") + b"ignored")
            with self.assertRaises(ValueError):
                read_frame(stream)
            self.assertEqual(stream.tell(), 4)

    def test_http_variants(self):
        for media in ("application/json", "application/vnd.msgpack"):
            for coding in ("identity", "gzip"):
                headers, body = response_variant(PROFILE, media, coding)
                self.assertEqual(headers["Content-Type"], media)
                self.assertEqual(headers["Vary"], "Accept, Accept-Encoding")
                self.assertEqual(int(headers["Content-Length"]), len(body))
                if coding == "gzip":
                    self.assertEqual(headers["Content-Encoding"], "gzip")
                    body = gzip.decompress(body)
                else:
                    self.assertNotIn("Content-Encoding", headers)
                decoded = json.loads(body) if media == "application/json" else unpack(body)
                self.assertEqual(decoded, PROFILE)

    def test_variant_rejects_unsupported_dimensions(self):
        for media, coding in (("application/cbor", "identity"),
                              ("application/json", "unknown")):
            with self.assertRaises(ValueError):
                response_variant(PROFILE, media, coding)
        with self.assertRaises(ValueError):
            response_variant({"n": 2**53}, "application/vnd.msgpack", "identity")

    def test_varints(self):
        for n, h in [(0, "00"), (127, "7f"), (128, "8001"),
                     (300, "ac02"), (2**64-1, "ffffffffffffffffff01")]:
            self.assertEqual(uint_varint(n).hex(), h)
        for n in (-1, 2**64, True):
            with self.assertRaises(ValueError):
                uint_varint(n)

    def test_fixed_proto_layout(self):
        self.assertEqual(PROTO_PROFILE,
                         b"\x0a\x06user-a\x12\x05alice\x18\x01")
        self.assertEqual(b"\x08" + uint_varint(300), b"\x08\xac\x02")

    def test_sensor_reading_sizes(self):
        text = b'{"t":22.5,"h":65,"ts":1705329600}'
        fixed = bytes.fromhex(
            "a3 61 68 18 41 61 74 f9 4d a0 62 74 73 1a 65 a5 43 c0")
        self.assertEqual((len(text), len(fixed)), (33, 18))
        built = (b"\xa3\x61h\x18\x41\x61t\xf9" + struct.pack(">e", 22.5)
                 + b"\x62ts\x1a" + struct.pack(">I", 1705329600))
        self.assertEqual(built, fixed)
        # A 64-bit float takes six bytes more than a 16-bit one.
        self.assertEqual(len(fixed) + 8 - 2, 24)

    def test_fixed_cbor_header_and_size(self):
        self.assertEqual(CBOR_PROFILE,
                         b"\xa3\x62id\x66user-a\x68username\x65alice"
                         b"\x68verified\xf5")


if __name__ == "__main__":
    unittest.main()
