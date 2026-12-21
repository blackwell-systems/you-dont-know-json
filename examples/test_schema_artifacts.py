import unittest

from schema_artifacts import candidate, openapi_bio_validator


class ArtifactTest(unittest.TestCase):
    def test_typing_does_not_execute_schema(self):
        self.assertEqual(candidate.bio, 3)
        self.assertFalse(openapi_bio_validator().is_valid({
            "bio": candidate.bio
        }))

    def test_linked_body_schema(self):
        validator = openapi_bio_validator()
        self.assertTrue(validator.is_valid({"bio": None}))
        self.assertTrue(validator.is_valid({"bio": "Hello"}))
        self.assertFalse(validator.is_valid({"bio": "Hello", "verified": True}))
