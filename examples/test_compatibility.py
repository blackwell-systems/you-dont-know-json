import json
import unittest

from compatibility import V1, V2, outcomes, read_v1, read_v2


class CompatibilityTest(unittest.TestCase):
    def test_matrix(self):
        self.assertEqual(list(outcomes()), [
            ("v1 closed", "accept", "reject"),
            ("v1 open", "accept", "accept"),
            ("v2", "accept", "accept"),
        ])

    def test_v1_projection(self):
        self.assertEqual(
            read_v1(json.loads(V1), closed=False),
            read_v1(json.loads(V2), closed=False),
        )

    def test_omitted_and_null(self):
        old = json.loads(V1)
        self.assertNotIn("bio", read_v2(old))
        self.assertIsNone(read_v2({**old, "bio": None})["bio"])
        self.assertEqual(read_v2({**old, "bio": ""})["bio"], "")

    def test_invalid_required_fields(self):
        for value in (None, [], {}, {"id": 1, "username": "alice"}):
            for closed in (False, True):
                with self.subTest(value=value, closed=closed):
                    with self.assertRaises(ValueError):
                        read_v1(value, closed=closed)

    def test_invalid_new_field(self):
        with self.assertRaises(ValueError):
            read_v2({**json.loads(V1), "bio": 7})


if __name__ == "__main__":
    unittest.main()
