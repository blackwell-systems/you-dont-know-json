import unittest

from lxml.etree import XMLSyntaxError
from xml_contracts import COMPLETE, INCOMPLETE, xml_observation


class XMLContracts(unittest.TestCase):
    def test_valid_and_selected(self):
        self.assertEqual(xml_observation(COMPLETE), (True, ["alice"]))

    def test_well_formed_not_schema_valid(self):
        self.assertEqual(xml_observation(INCOMPLETE), (False, []))

    def test_bad_xml_fails_before_schema(self):
        with self.assertRaises(XMLSyntaxError):
            xml_observation(b"<profile>")
