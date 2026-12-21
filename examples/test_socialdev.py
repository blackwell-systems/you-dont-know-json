import gzip
import json
import unittest
import xml.etree.ElementTree as ET

from socialdev import PROFILE, decode_bio_update, encode_profile


class SocialDevTest(unittest.TestCase):
    def test_same_values_in_both_representations(self):
        json_bytes, xml_bytes = encode_profile()
        self.assertEqual(json.loads(json_bytes), PROFILE)
        root = ET.fromstring(xml_bytes)
        self.assertEqual(root.tag, "user")
        recovered = {}
        for child in root:
            if child.tag == "skills":
                recovered[child.tag] = [item.text for item in child]
            elif child.tag == "verified":
                self.assertIn(child.text, ("true", "false"))
                recovered[child.tag] = child.text == "true"
            elif child.tag in {"followers", "following"}:
                recovered[child.tag] = int(child.text)
            else:
                recovered[child.tag] = child.text
        self.assertEqual(recovered, PROFILE)
        self.assertEqual((len(json_bytes), len(xml_bytes)), (193, 292))
        for data in (json_bytes, xml_bytes):
            self.assertEqual(gzip.decompress(gzip.compress(data)), data)

    def test_bio_values(self):
        self.assertEqual(decode_bio_update('{"bio":"Hello"}'), "Hello")
        self.assertEqual(decode_bio_update('{"bio":""}'), "")
        self.assertIsNone(decode_bio_update('{"bio":null}'))

    def test_disallowed_updates(self):
        for text in (
            '{}', 'null', '[]', '{"verified":true}',
            '{"bio":"a","verified":true}', '{"bio":3}',
            '{"bio":true}', '{"bio":[]}', '{"bio":{}}',
            '{"bio":NaN}', '{"bio":Infinity}',
            '{"bio":"a","bio":"b"}', '{"bio":"a",}', '{"bio":',
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                decode_bio_update(text)


if __name__ == "__main__":
    unittest.main()
