import json
import unittest

from duplicate_names import reject_duplicate_names


class DuplicateNamesTest(unittest.TestCase):
    def test_unique_nested_names(self):
        self.assertEqual(
            json.loads('{"quantity":1,"item":{"quantity":2}}',
                       object_pairs_hook=reject_duplicate_names),
            {"quantity": 1, "item": {"quantity": 2}},
        )

    def test_duplicate_at_each_depth(self):
        for text in ('{"x":1,"x":2}', '{"item":{"x":1,"x":2}}'):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "duplicate name: x"):
                json.loads(text, object_pairs_hook=reject_duplicate_names)

    def test_default_behavior_for_this_runtime(self):
        self.assertEqual(json.loads('{"quantity":1,"quantity":2}'), {"quantity": 2})


if __name__ == "__main__":
    unittest.main()
