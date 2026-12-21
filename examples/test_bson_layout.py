import struct
import unittest

from bson_layout import int32_doc, int64_doc, binary_doc


class BSONLayoutTests(unittest.TestCase):
    def test_int32_golden(self):
        self.assertEqual(int32_doc, bytes.fromhex(
            "0c 00 00 00 10 6e 00 07 00 00 00 00"
        ))

    def test_int64_golden(self):
        self.assertEqual(int64_doc, bytes.fromhex(
            "10 00 00 00 12 6e 00 07 00 00 00 00 00 00 00 00"
        ))

    def test_binary_golden(self):
        self.assertEqual(binary_doc, bytes.fromhex(
            "10 00 00 00 05 62 00 03 00 00 00 00 00 ff 01 00"
        ))

    def test_document_lengths(self):
        for doc in (int32_doc, int64_doc, binary_doc):
            self.assertEqual(struct.unpack_from("<i", doc)[0], len(doc))
            self.assertEqual(doc[-1], 0)

    def test_width_is_not_inferred_from_mathematical_value(self):
        self.assertEqual(struct.unpack_from("<i", int32_doc, 7)[0], 7)
        self.assertEqual(struct.unpack_from("<q", int64_doc, 7)[0], 7)
        self.assertNotEqual(int32_doc[4], int64_doc[4])


if __name__ == "__main__":
    unittest.main()
