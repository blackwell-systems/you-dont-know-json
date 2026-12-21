"""Run a bounded local Python encode/decode exercise (not network timing)."""
import json
import statistics
import time

import msgpack

from wire_formats import dataset, json_bytes, pack


def decode_msgpack(raw):
    # Trusted generated data, not the guarded untrusted-message decoder.
    return msgpack.unpackb(raw, raw=False, strict_map_key=True)


# tag::measure-time[]
def median_ms(operation, repetitions=30, rounds=7):
    # Warm each operation once before timing.
    operation()
    batches = []
    for _ in range(rounds):
        start = time.perf_counter_ns()
        for _ in range(repetitions):
            operation()
        elapsed = time.perf_counter_ns() - start
        batches.append(elapsed / repetitions / 1_000_000)
    return statistics.median(batches), min(batches), max(batches)
# end::measure-time[]


def main():
    value = dataset(1000)
    json_raw, msgpack_raw = json_bytes(value), pack(value)
    assert json.loads(json_raw) == value
    assert decode_msgpack(msgpack_raw) == value
    for name, encode, decode in (
        ("JSON", lambda: json_bytes(value), lambda: json.loads(json_raw)),
        ("MessagePack", lambda: pack(value), lambda: decode_msgpack(msgpack_raw)),
    ):
        for direction, operation in (("encode", encode), ("decode", decode)):
            median, low, high = median_ms(operation)
            print(f"{name:12} {direction:6} {median:.3f} ms"
                  f" (batch mean range {low:.3f} to {high:.3f})")


if __name__ == "__main__":
    main()
