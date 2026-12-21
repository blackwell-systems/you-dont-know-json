import unittest

from jsonschema import Draft202012Validator

from schema_evolution import OLD, NEW, V1, V2, V2_REQUIRED, observations, narrowing
from schema_kinds import explain_kind


class EvolutionTest(unittest.TestCase):
    def test_directional_results(self):
        self.assertEqual(list(observations()), [
            ("v1 closed", True, False),
            ("v2 optional", True, True),
            ("v2 required", False, True),
        ])

    def test_printed_narrowing(self):
        self.assertEqual(narrowing(), [True, False])

    def test_notices_by_kind(self):
        self.assertEqual(explain_kind({"type": "follow", "user": "user-b"}), [])
        self.assertEqual(explain_kind({"type": "comment", "user": "user-b", "text": 7}), [("/text", "type")])
        for value in ({}, [], {"type": []}, {"type": "erase"}):
            with self.subTest(value=value):
                self.assertEqual(explain_kind(value), [("/type", "unknown kind")])

    def test_open_schema_new_constraint_can_narrow(self):
        open_v1 = {**V1, "additionalProperties": True}
        open_v2 = {**V2, "additionalProperties": True}
        value = {**OLD, "bio": 42}
        self.assertTrue(Draft202012Validator(open_v1).is_valid(value))
        self.assertFalse(Draft202012Validator(open_v2).is_valid(value))

    def test_optional_accepts_null(self):
        value = {**NEW, "bio": None}
        self.assertTrue(Draft202012Validator(V2).is_valid(value))
        self.assertTrue(Draft202012Validator(V2_REQUIRED).is_valid(value))
