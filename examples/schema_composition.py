"""Show why closing an object inside a branch can defeat composition."""
from jsonschema import Draft202012Validator

DIALECT = "https://json-schema.org/draft/2020-12/schema"


# tag::closed-branch[]
IDENTITY = {
    "type": "object",
    "properties": {"id": {"type": "string"}},
    "required": ["id"],
}

BIOGRAPHY = {
    "type": "object",
    "properties": {"bio": {"type": ["string", "null"]}},
    "required": ["bio"],
}

CLOSED_BRANCH = {
    "$schema": DIALECT,
    "allOf": [
        {**IDENTITY, "additionalProperties": False},
        BIOGRAPHY,
    ],
}
# end::closed-branch[]


# tag::evaluated-branch[]
CLOSED_COMBINATION = {
    "$schema": DIALECT,
    "allOf": [IDENTITY, BIOGRAPHY],
    "unevaluatedProperties": False,
}
# end::evaluated-branch[]


def observations():
    instance = {"id": "user-5f9d88c", "bio": "Hello"}
    for name, schema in (("closed branch", CLOSED_BRANCH),
                         ("closed combination", CLOSED_COMBINATION)):
        Draft202012Validator.check_schema(schema)
        yield name, Draft202012Validator(schema).is_valid(instance)


if __name__ == "__main__":
    for name, result in observations():
        print(f"{name}: {result}")
