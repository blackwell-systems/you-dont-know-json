from copy import deepcopy
import json
import unittest

from fastavro._read_common import SchemaResolutionError
from google.protobuf import json_format

from archive_migrate import LINES, admit, compare, read_any, write_archive
from future_evolution import AVRO_V1, AVRO_V2, proto_class, relay_observations, resolve_avro


class ArchiveMigration(unittest.TestCase):
    def test_refused_events(self):
        for text in LINES[1:] + ['{"id":"e5"}', '{"id":"e5","views":-1}', '{"id":"e5","views":2147483648}', "[]"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                admit(json.loads(text))

    def test_library_options_refuse_them_too(self):
        for text in LINES[1:]:
            with self.subTest(text=text), self.assertRaises(Exception):
                write_archive([json.loads(text)], strict=True, validator=True)

    def test_one_reader_for_both_files(self):
        events = [{"id": "e1", "views": 2}, {"id": "e2", "views": 2**31 - 1}]
        lines = "".join(json.dumps(e) + "\n" for e in events).encode()
        self.assertEqual(list(read_any(lines)), list(read_any(write_archive(events))))

    def test_old_lines_are_decoded_strictly(self):
        for line in (b'{"id":"e5","views":2,"views":9}', b'{"id":"e5","views":NaN}'):
            with self.subTest(line=line), self.assertRaises(ValueError):
                list(read_any(line + b"\n"))

    def test_faithful_copy_has_no_difference(self):
        self.assertEqual(list(compare([{"id": "e1", "views": 2}])), [])


class AvroEvolution(unittest.TestCase):
    def test_new_reader_fills_missing_field_from_default(self):
        raw, read = resolve_avro(AVRO_V1, AVRO_V2, {"id": "e1", "views": 2})
        self.assertEqual(read, {"id":"e1", "views":2, "source":"socialdev"})
        self.assertIsInstance(raw, bytes)

    def test_old_reader_ignores_new_writer_field(self):
        _, read = resolve_avro(AVRO_V2, AVRO_V1,
            {"id":"e1", "views":2, "source":"web"})
        self.assertEqual(read, {"id":"e1", "views":2})

    def test_new_reader_without_default_cannot_read_old_record(self):
        no_default = deepcopy(AVRO_V2)
        del no_default["fields"][2]["default"]
        with self.assertRaises(SchemaResolutionError):
            resolve_avro(AVRO_V1, no_default, {"id":"e1", "views":2})

    def test_incompatible_type_fails_resolution(self):
        incompatible = deepcopy(AVRO_V1)
        incompatible["fields"][1]["type"] = "string"
        with self.assertRaises(SchemaResolutionError):
            resolve_avro(AVRO_V1, incompatible, {"id":"e1", "views":2})


class ProtobufEvolution(unittest.TestCase):
    def test_binary_relay_preserves_unknown_field_in_observed_runtime(self):
        self.assertEqual(relay_observations(), ("socialdev", ""))

    def test_old_json_reader_rejects_unknown_by_default(self):
        old, new = proto_class(1), proto_class(2)
        data = json_format.MessageToJson(new(id="e1", views=2, source="web"))
        with self.assertRaises(json_format.ParseError):
            json_format.Parse(data, old())

    def test_old_json_reader_can_discard_when_option_enabled(self):
        old, new = proto_class(1), proto_class(2)
        data = json_format.MessageToJson(new(id="e1", views=2, source="web"))
        decoded = json_format.Parse(data, old(), ignore_unknown_fields=True)
        self.assertEqual((decoded.id, decoded.views), ("e1", 2))
        recovered = new.FromString(decoded.SerializeToString())
        self.assertEqual(recovered.source, "")

    def test_binary_payload_does_not_explain_field_names(self):
        old, new = proto_class(1), proto_class(2)
        raw = new(id="e1", views=2, source="web").SerializeToString()
        decoded = old.FromString(raw)
        self.assertEqual((decoded.id, decoded.views), ("e1", 2))
        self.assertFalse(hasattr(decoded, "source"))
