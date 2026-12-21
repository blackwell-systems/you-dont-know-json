import unittest

from jsonschema import Draft202012Validator

from schema_constraints import (
    PROFILE_FIELDS, POSITIONAL, EXACT_TUPLE, EXTENSIONS, CONTACT,
    multiple_of_observations,
)


class ConstraintTest(unittest.TestCase):
    def test_username_and_skills(self):
        v = Draft202012Validator(PROFILE_FIELDS)
        self.assertTrue(v.is_valid({"username": "alice_2", "skills": []}))
        for bad in ("ab", "Alice", "alice\n", "al!ce", "1alice", "a" * 21):
            self.assertFalse(v.is_valid({"username": bad, "skills": []}))
        for bad in (["Go", "Go"], [""], [1], ["x"] * 21):
            self.assertFalse(v.is_valid({"username": "alice", "skills": bad}))
        self.assertTrue(v.is_valid({"username": "alice", "skills": ["Go", "go"]}))

    def test_tuple_requires_min_items(self):
        partial = ["user-5f9d88c"]
        self.assertTrue(Draft202012Validator(POSITIONAL).is_valid(partial))
        exact = Draft202012Validator(EXACT_TUPLE)
        self.assertFalse(exact.is_valid(partial))
        self.assertTrue(exact.is_valid(["id", 0, True]))
        self.assertFalse(exact.is_valid(["id", 0, True, None]))
        self.assertFalse(exact.is_valid(["id", -1, True]))
        self.assertFalse(exact.is_valid(["id", True, True]))

    def test_pattern_overlap(self):
        v = Draft202012Validator(EXTENSIONS)
        self.assertTrue(v.is_valid({"x-location": "Mesa", "read-count": 2}))
        self.assertFalse(v.is_valid({"x-count": 2}))
        self.assertFalse(v.is_valid({"x-count": "2"}))
        self.assertFalse(v.is_valid({"unknown": "value"}))

    def test_conditional_contact(self):
        v = Draft202012Validator(CONTACT)
        for valid in ({"contact": "none"},
                      {"contact": "email", "email": "alice@example.com"}):
            self.assertTrue(v.is_valid(valid))
        for bad in ({}, {"contact": "email"},
                    {"contact": "none", "email": "a"}, {"contact": "phone"}):
            self.assertFalse(v.is_valid(bad))

    def test_multiple_of_numeric_mapping(self):
        self.assertEqual(multiple_of_observations(), (False, True))

    def test_contains_cardinality(self):
        v = Draft202012Validator({
            "type": "array", "items": {"type": "string"},
            "contains": {"const": "Go"}, "minContains": 1, "maxContains": 1,
        })
        self.assertTrue(v.is_valid(["Go", "Python"]))
        self.assertFalse(v.is_valid(["Python"]))
        self.assertFalse(v.is_valid(["Go", "Go"]))
        self.assertFalse(v.is_valid(["Go", 1]))
