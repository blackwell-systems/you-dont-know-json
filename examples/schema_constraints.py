"""Exercise keyword applicability, collection constraints and representation."""
import json
from decimal import Decimal

from jsonschema import Draft202012Validator


# tag::profile-constraints[]
PROFILE_FIELDS = {
    "type": "object",
    "properties": {
        "username": {
            "type": "string", "minLength": 3, "maxLength": 20,
            "pattern": "^[a-z]",
            "not": {"pattern": "[^a-z0-9_]"},
        },
        "skills": {
            "type": "array",
            "items": {"type": "string", "minLength": 1},
            "maxItems": 20, "uniqueItems": True,
        },
    },
    "required": ["username", "skills"],
    "additionalProperties": False,
}
# end::profile-constraints[]


# tag::tuple-constraints[]
POSITIONAL = {
    "type": "array",
    "prefixItems": [
        {"type": "string"},
        {"type": "integer", "minimum": 0},
        {"type": "boolean"},
    ],
    "items": False,
}
EXACT_TUPLE = {**POSITIONAL, "minItems": 3}
# end::tuple-constraints[]


# tag::dynamic-properties[]
EXTENSIONS = {
    "type": "object",
    "patternProperties": {
        "^x-": {"type": "string"},
        "-count$": {"type": "integer", "minimum": 0},
    },
    "additionalProperties": False,
}
# end::dynamic-properties[]


# tag::conditional[]
CONTACT = {
    "type": "object",
    "properties": {
        "contact": {"enum": ["email", "none"]},
        "email": {"type": "string", "minLength": 1},
    },
    "required": ["contact"],
    "if": {"properties": {"contact": {"const": "email"}}},
    "then": {"required": ["email"]},
    "else": {"not": {"required": ["email"]}},
    "additionalProperties": False,
}
# end::conditional[]


# tag::decimal-constraint[]
def multiple_of_observations():
    schema_text = '{"type":"number","multipleOf":0.1}'
    number_text = "0.3"
    binary = Draft202012Validator(json.loads(schema_text))
    decimal = Draft202012Validator(
        json.loads(schema_text, parse_float=Decimal)
    )
    return (
        binary.is_valid(json.loads(number_text)),
        decimal.is_valid(json.loads(number_text, parse_float=Decimal)),
    )
# end::decimal-constraint[]


if __name__ == "__main__":
    partial = ["user-5f9d88c"]
    print("prefix only:", Draft202012Validator(POSITIONAL).is_valid(partial))
    print("exact length:", Draft202012Validator(EXACT_TUPLE).is_valid(partial))
    print("binary, decimal:", *multiple_of_observations())
