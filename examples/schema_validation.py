"""Validate decoded values using a pinned schema dialect."""
# tag::setup[]
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from duplicate_names import reject_duplicate_names
from socialdev import reject_constant

SCHEMA_DIR = Path(__file__).parent
# end::setup[]


# tag::schema-load[]
def load_validator(name):
    schema = json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))
    dialect = "https://json-schema.org/draft/2020-12/schema"
    if schema.get("$schema") != dialect:
        raise ValueError("unexpected schema dialect")
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)
# end::schema-load[]


# tag::bio[]
BIO = load_validator("bio-update.schema.json")
# end::bio[]


# tag::validate-bio[]
def validate_bio(text):
    value = json.loads(
        text,
        object_pairs_hook=reject_duplicate_names,
        parse_constant=reject_constant,
    )
    BIO.validate(value)
    return value["bio"]
# end::validate-bio[]


# tag::require-formats[]
def require_formats(*names):
    checker = FormatChecker()
    missing = set(names) - checker.checkers.keys()
    if missing:
        raise RuntimeError(f"unsupported formats: {sorted(missing)}")
    return checker
# end::require-formats[]


# tag::format-policy[]
def format_observations():
    schema = {"type": "string", "format": "uuid"}
    value = "not-a-uuid"
    annotation = Draft202012Validator(schema)
    checker = require_formats("uuid")
    assertion = Draft202012Validator(schema, format_checker=checker)
    return annotation.is_valid(value), assertion.is_valid(value)
# end::format-policy[]


# tag::annotation-policy[]
def annotation_observations():
    schema = {
        "type": "object",
        "properties": {
            "verified": {"type": "boolean", "readOnly": True},
            "bio": {"type": "string", "default": ""},
        },
    }
    value = {"verified": True}
    Draft202012Validator(schema).validate(value)
    return value
# end::annotation-policy[]


if __name__ == "__main__":
    for doc in ('{"bio":"Hello"}', '{"bio":null}', '{"bio":""}',
                '{}', '{"bio":3}', '{"bio":"x","verified":true}'):
        print(f"{doc}: {BIO.is_valid(json.loads(doc))}")
    print("format default, checked:", *format_observations())
    checker = FormatChecker()
    print("date-time checker available:", "date-time" in checker.checkers)
    print("invalid date-time accepted:",
          Draft202012Validator(
              {"type": "string", "format": "date-time"},
              format_checker=checker,
          ).is_valid("not-a-timestamp"))
    print("annotation check:", annotation_observations())
