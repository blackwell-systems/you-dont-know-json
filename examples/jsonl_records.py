"""Bounded blocking binary-stream reader for a selected JSON Lines profile."""
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import tempfile

from duplicate_names import reject_duplicate_names

MAX_PAYLOAD = 16_384


def reject_constant(token):
    raise ValueError("non-JSON numeric token")


def finite_float(token):
    value = float(token)
    if not math.isfinite(value):
        raise ValueError("number outside profile")
    return value


def bounded_int(token):
    if len(token.lstrip("-")) > 309:
        raise ValueError("integer outside profile")
    return int(token)


# tag::decode[]
def decode_payload(payload):
    if b"\r" in payload:
        raise ValueError("interior CR outside profile")
    return json.loads(
        payload.decode("utf-8"),
        object_pairs_hook=reject_duplicate_names,
        parse_constant=reject_constant,
        parse_int=bounded_int,
        parse_float=finite_float,
    )
# end::decode[]


# tag::record[]
@dataclass(frozen=True)
class Record:
    number: int
    start: int
    end: int
    terminated: bool
    value: object = None
    issue: str | None = None
# end::record[]


# tag::frame[]
def read_frame(source, limit):
    raw = source.readline(limit + 2)
    if not raw:
        return None
    consumed = len(raw)
    terminated = raw.endswith(b"\n")
    if not terminated and len(raw) == limit + 2:
        # Discard the rest of this oversized physical line.
        while not terminated:
            part = source.readline(limit + 2)
            if not part:
                break
            consumed += len(part)
            terminated = part.endswith(b"\n")
        return None, consumed, terminated, "oversized"
    if terminated:
        raw = raw[:-1]
        if raw.endswith(b"\r"):
            raw = raw[:-1]
    if len(raw) > limit:
        return None, consumed, terminated, "oversized"
    return raw, consumed, terminated, None
# end::frame[]


# tag::records[]
def records(source, limit=MAX_PAYLOAD, require_lf=False,
            start=0, number=0):
    if limit < 1:
        raise ValueError("limit must be positive")
    while (frame := read_frame(source, limit)) is not None:
        payload, consumed, terminated, issue = frame
        end = start + consumed
        number += 1
        value = None
        if not issue:
            if require_lf and not terminated:
                issue = "unterminated"
            else:
                try:
                    value = decode_payload(payload)
                except (ValueError, RecursionError):
                    issue = "invalid-json-or-profile"
        yield Record(number, start, end, terminated, value, issue)
        start = end
# end::records[]


def check_json_model(value, active=None):
    if active is None:
        active = set()
    if type(value) in (dict, list):
        identity = id(value)
        if identity in active:
            raise ValueError("cyclic value")
        active.add(identity)
        try:
            if type(value) is dict:
                for key, child in value.items():
                    if type(key) is not str:
                        raise ValueError("object keys must be strings")
                    check_json_model(child, active)
            else:
                for child in value:
                    check_json_model(child, active)
        finally:
            active.remove(identity)
    elif type(value) not in (str, int, float, bool, type(None)):
        raise ValueError("value outside JSON model")


# tag::write[]
def encode_record(value, limit=MAX_PAYLOAD):
    # The fixture accepts acyclic values already in the JSON model.
    check_json_model(value)
    payload = json.dumps(
        value, ensure_ascii=False, allow_nan=False,
        separators=(",", ":")
    ).encode("utf-8")
    if len(payload) > limit:
        raise ValueError("encoded record exceeds byte limit")
    decode_payload(payload)  # Match the selected reader policy.
    return payload + b"\n"


def write_record(destination, value, limit=MAX_PAYLOAD):
    record = encode_record(value, limit)
    if destination.write(record) != len(record):
        raise OSError("short record write")
# end::write[]


# tag::export[]
def profiles(count):
    for i in range(count):
        yield {"id": f"user-{i:08d}",
               "username": f"dev{i:08d}",
               "verified": i % 3 == 0,
               "bio": "Software engineer"}


def publish_export(destination, values):
    destination = Path(destination)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(
                dir=destination.parent, delete=False) as out:
            temp = Path(out.name)
            for value in values:
                write_record(out, value)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, destination)
        temp = None
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
# end::export[]
