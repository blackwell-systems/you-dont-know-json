"""Local reference resolution and recursive schema evaluation."""
import json
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).parent
DIALECT = "https://json-schema.org/draft/2020-12/schema"


def read_schema(name):
    schema = json.loads((ROOT / name).read_text(encoding="utf-8"))
    if schema.get("$schema") != DIALECT:
        raise ValueError("unexpected dialect")
    Draft202012Validator.check_schema(schema)
    return schema


# tag::registry[]
def profile_validator():
    common = read_schema("common-profile.schema.json")
    public = read_schema("public-profile.schema.json")
    registry = Registry().with_resource(
        common["$id"], Resource.from_contents(common)
    )
    return Draft202012Validator(public, registry=registry)
# end::registry[]


# tag::pointer[]
def pointer(path):
    tokens = (str(part).replace("~", "~0").replace("/", "~1")
              for part in path)
    return "".join("/" + token for token in tokens)
# end::pointer[]


# tag::root-diagnostics[]
def diagnostics(validator, instance):
    return [
        (pointer(error.absolute_path), error.validator)
        for error in validator.iter_errors(instance)
    ]
# end::root-diagnostics[]


def tree_validator():
    return Draft202012Validator(
        read_schema("comment-tree.schema.json"), registry=Registry()
    )


if __name__ == "__main__":
    v = profile_validator()
    print("valid profile:", v.is_valid({
        "id": "user-5f9d88c", "username": "alice", "bio": None
    }))
    print("invalid profile:", diagnostics(v, {
        "id": "wrong", "username": "alice", "bio": None
    }))
    tree = {"text": "root", "replies": [
        {"text": 7, "replies": []}
    ]}
    print("invalid comment:", diagnostics(tree_validator(), tree))
    print("escaped pointer:", pointer(["metadata", "a/b~c"]))
