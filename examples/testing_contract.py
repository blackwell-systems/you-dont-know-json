"""Small consumer contract and deliberately weakened schema variants.

The loopback client is a teaching fixture, not a general HTTP client.
"""
from copy import deepcopy
from http.client import HTTPConnection
import json
import re

from jsonschema import Draft202012Validator
from jsonl_records import decode_payload
from pipeline_event import SCHEMAS, event


class ContractFailure(ValueError):
    pass


# tag::consumer[]
def consume_profile(status, headers, body, expected_id):
    if status != 200:
        raise ContractFailure("unexpected status")
    if headers.get("Content-Type") != "application/json":
        raise ContractFailure("unexpected representation")
    if headers.get("Content-Encoding") not in (None, "identity"):
        raise ContractFailure("unexpected coding")
    try:
        value = decode_payload(body)
    except (ValueError, RecursionError) as exc:
        raise ContractFailure("invalid response") from exc
    if (type(value) is not dict
            or value.get("id") != expected_id
            or type(value.get("username")) is not str):
        raise ContractFailure("missing consumer data")
    return value["username"]
# end::consumer[]


def fetch_username(port, user):
    # Only the selected loopback profile is valid for this teaching client.
    if not re.fullmatch(r"user-[a-z]", user):
        raise ValueError("outside selected profile")
    conn = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request("GET", f"/v1/users/{user}", headers={
            "Accept": "application/json", "Accept-Encoding": "identity"})
        response = conn.getresponse()
        data = response.read(4097)
        if len(data) > 4096:
            raise ContractFailure("response too large")
        return consume_profile(response.status, response.headers, data, user)
    finally:
        conn.close()


# tag::schema-mutants[]
def schema_witnesses():
    original = SCHEMAS[1].schema
    weaker_minimum = deepcopy(original)
    weaker_minimum["properties"]["views"]["minimum"] = 0
    optional_views = deepcopy(original)
    optional_views["required"].remove("views")
    return [
        ("zero views", weaker_minimum, event("e", views=0)),
        ("missing views", optional_views,
         {k: v for k, v in event("e").items() if k != "views"}),
    ]
# end::schema-mutants[]


def witness_results():
    original = SCHEMAS[1]
    return [(name, original.is_valid(value),
             Draft202012Validator(mutant).is_valid(value))
            for name, mutant, value in schema_witnesses()]


# tag::witness-run[]
def show_witnesses():
    for name, weakened, value in schema_witnesses():
        print(name,
              "| original:", SCHEMAS[1].is_valid(value),
              "| weakened:",
              Draft202012Validator(weakened).is_valid(value))
# end::witness-run[]


if __name__ == "__main__":
    show_witnesses()
