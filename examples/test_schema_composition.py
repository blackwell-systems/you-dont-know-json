import unittest

from jsonschema import Draft202012Validator

from schema_composition import CLOSED_COMBINATION, observations


class SchemaCompositionTest(unittest.TestCase):
    def test_composition_observation(self):
        self.assertEqual(list(observations()), [
            ("closed branch", False), ("closed combination", True),
        ])

    def test_closed_combination(self):
        validator = Draft202012Validator(CLOSED_COMBINATION)
        self.assertTrue(validator.is_valid({"id": "x", "bio": None}))
        for value in (
            {"id": "x"},
            {"bio": "hello"},
            {"id": 7, "bio": "hello"},
            {"id": "x", "bio": 7},
            {"id": "x", "bio": "hello", "verified": True},
        ):
            with self.subTest(value=value):
                self.assertFalse(validator.is_valid(value))

    def test_any_of_and_one_of(self):
        branches = [{"type": "number"}, {"minimum": 0, "type": "number"}]
        any_of = Draft202012Validator({"anyOf": branches})
        one_of = Draft202012Validator({"oneOf": branches})
        self.assertTrue(any_of.is_valid(3))
        self.assertFalse(one_of.is_valid(3))
        self.assertTrue(one_of.is_valid(-1))
        self.assertFalse(any_of.is_valid("3"))
