import unittest

from jsonschema import Draft202012Validator
from referencing import Registry
from referencing.exceptions import Unresolvable

from schema_references import (
    read_schema, profile_validator, tree_validator, pointer, diagnostics,
)


class ReferenceTest(unittest.TestCase):
    def test_explicit_registry_and_pointer(self):
        v = profile_validator()
        self.assertTrue(v.is_valid({
            "id": "user-5f9d88c", "username": "alice", "bio": None
        }))
        self.assertCountEqual(diagnostics(v, {
            "id": "wrong", "username": "alice", "bio": None
        }), [("/id", "pattern"), ("/id", "minLength")])

    def test_missing_resource_fails(self):
        v = Draft202012Validator(
            read_schema("public-profile.schema.json"), registry=Registry()
        )
        with self.assertRaises(Unresolvable):
            v.validate({"id": "user-x", "username": "alice", "bio": None})

    def test_recursive_schema(self):
        v = tree_validator()
        self.assertTrue(v.is_valid({
            "text": "parent", "replies": [{"text": "child", "replies": []}]
        }))
        self.assertEqual(diagnostics(v, {
            "text": "parent", "replies": [{"text": 7, "replies": []}]
        }), [("/replies/0/text", "type")])
        self.assertFalse(v.is_valid({"text": "parent", "replies": [
            {"text": "child", "replies": []}
        ] * 9}))

    def test_pointer_tokens(self):
        self.assertEqual(pointer([]), "")
        self.assertEqual(pointer([""]), "/")
        self.assertEqual(pointer(["metadata", "a/b~c"]), "/metadata/a~1b~0c")
        self.assertEqual(pointer(["replies", 0, "text"]), "/replies/0/text")
        v = Draft202012Validator({
            "properties": {"a/b~c": {"type": "integer"}}
        })
        self.assertEqual(diagnostics(v, {"a/b~c": "x"}), [("/a~1b~0c", "type")])
