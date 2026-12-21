import json
import unittest
from decimal import Decimal

from duplicate_names import reject_duplicate_names
from representation import number_observations, string_observations


class RepresentationTest(unittest.TestCase):
    def test_numeric_representations(self):
        integer, binary, decimal = number_observations()
        self.assertEqual(integer, 9007199254740993)
        self.assertEqual(decimal, Decimal("0.12345678901234567890"))
        self.assertNotEqual(Decimal.from_float(binary), decimal)

    def test_escape_and_normalization(self):
        self.assertEqual(string_observations(), (True, False, True))

    def test_duplicate_after_escape_resolution(self):
        with self.assertRaisesRegex(ValueError, "duplicate name: id"):
            json.loads(r'{"id":1,"\u0069d":2}',
                       object_pairs_hook=reject_duplicate_names)

    def test_scalar_and_grammar(self):
        self.assertIsNone(json.loads("null"))
        self.assertEqual(json.loads("42"), 42)
        self.assertEqual(json.loads("[true,null,3]"), [True, None, 3])
        for text in ("01", "+1", ".5", "1.", "True", "[1,]", "{}{}",
                     "{'id': 1}", '"a\nb"'):
            with self.subTest(text=text), self.assertRaises(json.JSONDecodeError):
                json.loads(text)
