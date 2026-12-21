"""Optional QA for fixed, trusted specimens via libcbor 0.10 ABI.

This is not a production binding: use the library's own headers or a
maintained binding for real input, rather than reproducing an ABI.
Observed on x86_64 Linux with libcbor.so.0.10.2.
"""
import ctypes as c
from contextlib import contextmanager

from wire_formats import CBOR_PROFILE, PROFILE


class Error(c.Structure):
    _fields_ = [("position", c.c_size_t), ("code", c.c_int)]


class Result(c.Structure):
    _fields_ = [("error", Error), ("read", c.c_size_t)]


class Pair(c.Structure):
    _fields_ = [("key", c.c_void_p), ("value", c.c_void_p)]


def native():
    lib = c.CDLL("libcbor.so.0.10")
    def func(name, rest, *args):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = rest, list(args)
        return fn

    p = c.c_void_p
    load = func("cbor_load", p, c.c_char_p, c.c_size_t, c.POINTER(Result))
    decref = func("cbor_decref", None, c.POINTER(p))
    map_size = func("cbor_map_size", c.c_size_t, p)
    map_handle = func("cbor_map_handle", c.POINTER(Pair), p)
    string_length = func("cbor_string_length", c.c_size_t, p)
    string_handle = func("cbor_string_handle", p, p)
    is_map = func("cbor_isa_map", c.c_bool, p)
    is_string = func("cbor_isa_string", c.c_bool, p)
    is_bool = func("cbor_is_bool", c.c_bool, p)
    get_bool = func("cbor_get_bool", c.c_bool, p)
    is_uint = func("cbor_isa_uint", c.c_bool, p)
    get_uint = func("cbor_get_int", c.c_uint64, p)
    is_array = func("cbor_isa_array", c.c_bool, p)
    array_size = func("cbor_array_size", c.c_size_t, p)
    array_handle = func("cbor_array_handle", c.POINTER(p), p)

    @contextmanager
    def item(raw):
        result = Result()
        obj = p(load(raw, len(raw), c.byref(result)))
        if not obj:
            raise ValueError(f"libcbor rejected specimen: {result.error.code}")
        try:
            assert result.error.code == 0
            yield obj, result.read
        finally:
            decref(c.byref(obj))

    def field(obj):
        if is_string(obj):
            return c.string_at(string_handle(obj),
                               string_length(obj)).decode("utf-8")
        if is_bool(obj):
            return get_bool(obj)
        if is_uint(obj):
            return get_uint(obj)
        raise ValueError("unexpected specimen field")

    # Only program-owned byte specimens reach the native library.
    with item(CBOR_PROFILE) as (obj, read):
        assert is_map(obj) and read == len(CBOR_PROFILE)
        pairs = map_handle(obj)
        values = [(field(pairs[i].key), field(pairs[i].value))
                  for i in range(map_size(obj))]
        assert dict(values) == PROFILE and len(values) == len(PROFILE)
        print("profile", values)

    for raw in (b"\x07", b"\x18\x07"):
        with item(raw) as (obj, read):
            assert read == len(raw) and field(obj) == 7
            print("integer", raw.hex(), field(obj))

    for raw in (b"\x82\x01\x02", b"\x9f\x01\x02\xff"):
        with item(raw) as (obj, read):
            assert is_array(obj) and read == len(raw)
            assert [field(array_handle(obj)[i])
                    for i in range(array_size(obj))] == [1, 2]
            print("array", raw.hex(), [1, 2])

    with item(bytes.fromhex("a2 61 6e 01 61 6e 02")) as (obj, read):
        assert is_map(obj) and read == 7
        assert map_size(obj) == 2
        pairs = map_handle(obj)
        assert [(field(pairs[i].key), field(pairs[i].value))
                for i in range(2)] == [("n", 1), ("n", 2)]
        print("duplicate pairs retained, not an application validity result")

    with item(b"\x07\x08") as (obj, read):
        assert field(obj) == 7 and read == 1
        print("first item consumed", read, "of 2 bytes")
    try:
        with item(CBOR_PROFILE[:-1]):
            raise AssertionError("truncated specimen accepted")
    except ValueError:
        print("truncated specimen rejected")


if __name__ == "__main__":
    native()
