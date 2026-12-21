import json
import importlib.metadata
import unittest

from jsonschema import Draft202012Validator, ValidationError

from schema_validation import (
    BIO, annotation_observations, format_observations, require_formats,
    validate_bio,
)
from socialdev import decode_bio_update


class SchemaValidationTest(unittest.TestCase):
    def test_pinned_validator(self):
        self.assertEqual(importlib.metadata.version("jsonschema"), "4.26.0")

    def test_handwritten_equivalence_corpus(self):
        for text in (
            '{"bio":"Hello"}', '{"bio":null}', '{"bio":""}',
            '{"bio":3}', '{}', '{"bio":"x","verified":true}',
            '{"bio":true}', '{"bio":[]}', '{"bio":{}}',
            '[]', 'null', '42', '{"bio":"one","bio":"two"}',
            r'{"bio":"one","\u0062io":"two"}', '{"bio":NaN}',
        ):
            with self.subTest(text=text):
                try:
                    handwritten = decode_bio_update(text)
                except ValueError:
                    with self.assertRaises((ValueError, ValidationError)):
                        validate_bio(text)
                else:
                    self.assertEqual(validate_bio(text), handwritten)

    def test_parser_stage_rejects_duplicates(self):
        text = '{"bio":null,"bio":"Hello"}'
        self.assertTrue(BIO.is_valid(json.loads(text)))
        with self.assertRaises(ValueError):
            validate_bio(text)

    def test_format_configuration(self):
        self.assertEqual(format_observations(), (True, False))

    def test_unavailable_format_detected(self):
        with self.assertRaisesRegex(RuntimeError, "unsupported formats"):
            require_formats("not-a-known-format")

    def test_annotations_do_not_mutate_or_enforce_readonly(self):
        self.assertEqual(annotation_observations(), {"verified": True})

    def test_integer_mathematical_type_and_boolean(self):
        validator = Draft202012Validator({"type": "integer"})
        for value in (3, 3.0, -2):
            self.assertTrue(validator.is_valid(value))
        for value in (3.1, "3", True, None):
            self.assertFalse(validator.is_valid(value))

    def test_required_does_not_imply_object(self):
        validator = Draft202012Validator({"required": ["bio"]})
        self.assertTrue(validator.is_valid(42))
        self.assertFalse(validator.is_valid({}))
