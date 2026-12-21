"""Closed SocialDev event profiles and deterministic normalized effect."""
import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator


# tag::setup[]
class Rejected(ValueError):
    """This input can never be used. The pipeline is not at fault."""


SCHEMAS = {}
for v in (1, 2):
    schema = json.loads(Path(__file__).with_name(
        f"pipeline-event-v{v}.schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    SCHEMAS[v] = Draft202012Validator(schema)
# end::setup[]


# tag::normalize[]
def normalize(value):
    if type(value) is not dict or type(value.get("v")) is not int:
        raise Rejected("envelope")
    v = value["v"]
    if v not in SCHEMAS:
        raise Rejected("unknown-version")
    if not SCHEMAS[v].is_valid(value):
        raise Rejected("shape")
    delta = value["views"] if v == 1 else value["metric"]["delta"]
    if type(delta) is not int or type(value["occurred_at"]) is not int:
        raise Rejected("integer-profile")
    for name in ("event_id", "profile_id"):
        if not re.fullmatch("[A-Za-z0-9_-]{1,48}", value[name]):
            raise Rejected("identifier")
    return {"source": value["source"], "event_id": value["event_id"],
            "profile_id": value["profile_id"],
            "occurred_at": value["occurred_at"], "delta": delta}
# end::normalize[]


# tag::effect-bytes[]
def effect_bytes(event):
    text = json.dumps(event, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False)
    return text.encode("ascii")
# end::effect-bytes[]


# tag::event[]
def event(event_id, seconds=0, views=1, profile="user-a", v=1):
    value = {"source": "socialdev", "event_id": event_id,
             "profile_id": profile, "occurred_at": seconds, "v": v}
    if v == 1:
        value["views"] = views
    else:
        value["metric"] = {"name": "profile_view", "delta": views}
    return value
# end::event[]
