"""Compare accepted sets for explicitly closed profile schemas."""
from jsonschema import Draft202012Validator

DIALECT = "https://json-schema.org/draft/2020-12/schema"
V1 = {
    "$schema": DIALECT,
    "type": "object",
    "properties": {"id": {"type": "string"}, "username": {"type": "string"}},
    "required": ["id", "username"],
    "additionalProperties": False,
}
# tag::evolution-schema[]
V2 = {
    **V1,
    "properties": {
        **V1["properties"],
        "bio": {"type": ["string", "null"]},
    },
}
V2_REQUIRED = {**V2, "required": [*V2["required"], "bio"]}
# end::evolution-schema[]

OLD = {"id": "user-5f9d88c", "username": "alice"}
NEW = {**OLD, "bio": "Hello"}


def observations():
    for name, schema in (("v1 closed", V1), ("v2 optional", V2),
                         ("v2 required", V2_REQUIRED)):
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        yield name, validator.is_valid(OLD), validator.is_valid(NEW)


if __name__ == "__main__":
    for name, old, new in observations():
        print(f"{name}: {old}, {new}")
