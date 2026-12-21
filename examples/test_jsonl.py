import gzip
from io import BytesIO
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest

from jsonl_records import (encode_record, profiles, publish_export,
                           records, write_record)
from jsonl_checkpoint import import_export, import_path
from jsonl_filter import EXPORT, keep_verified
from jsonl_window import ordered_map
from jsonl_measure import generate, array_count, line_count


def read(body, **kwargs):
    return list(records(BytesIO(body), **kwargs))


def export(count):
    return b"".join(encode_record(x) for x in profiles(count))


class RecordTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(read(b""), [])

    def test_all_json_values(self):
        values = [None, False, 0, "", [], {}, [1, 2]]
        rows = read(b"".join(encode_record(v) for v in values))
        self.assertEqual([r.value for r in rows], values)
        self.assertTrue(all(r.issue is None for r in rows))

    def test_blank_not_null(self):
        rows = read(b"\nnull\n \t\n")
        self.assertEqual([r.issue for r in rows],
                         ["invalid-json-or-profile", None,
                          "invalid-json-or-profile"])

    def test_escaped_newline(self):
        body = encode_record({"message":"before\nafter"})
        self.assertEqual(body.count(b"\n"), 1)
        self.assertEqual(read(body)[0].value,
                         {"message":"before\nafter"})

    def test_offsets_utf8_crlf(self):
        first = '"é"\r\n'.encode()
        second = b"42\n"
        rows = read(first + second)
        self.assertEqual([(r.start, r.end) for r in rows],
                         [(0, 6), (6, 9)])
        self.assertEqual([r.value for r in rows], ["é",42])

    def test_missing_final_lf(self):
        self.assertEqual(read(b"123")[0].value, 123)
        self.assertFalse(read(b"123")[0].terminated)

    def test_strict_final_lf(self):
        row = read(b"123", require_lf=True)[0]
        self.assertEqual(row.issue, "unterminated")
        self.assertFalse(row.terminated)

    def test_invalid_json_followed_by_valid(self):
        rows = read(b'{"bad":\n{"ok":true}\n')
        self.assertIsNotNone(rows[0].issue)
        self.assertEqual(rows[1].value, {"ok":True})

    def test_deleted_separator(self):
        rows = read(b'1 2\n3\n')
        self.assertIsNotNone(rows[0].issue)
        self.assertEqual(rows[1].value, 3)

    # tag::boundary[]
    def test_exact_limit_both_terminators(self):
        for eol in (b"\n", b"\r\n"):
            rows = read(b"1234" + eol, limit=4)
            self.assertIsNone(rows[0].issue)
            self.assertEqual(rows[0].value, 1234)
            self.assertEqual(rows[0].end, 4 + len(eol))
    # end::boundary[]

    # tag::oversize[]
    def test_oversized_line_drained(self):
        rows = read(b"9"*100 + b"\r\n2\n", limit=4)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].issue, "oversized")
        self.assertEqual(rows[0].end, 102)
        self.assertEqual(rows[1].start, 102)
        self.assertEqual(rows[1].value, 2)
    # end::oversize[]

    def test_oversized_unterminated(self):
        row = read(b"x" * 100, limit=4)[0]
        self.assertEqual(row.issue, "oversized")
        self.assertFalse(row.terminated)
        self.assertEqual(row.end, 100)

    def test_oversize_with_lf_inside_read(self):
        self.assertEqual(read(b"12345\n",limit=4)[0].issue,
                         "oversized")

    def test_read_cap_even_during_discard(self):
        class Source(BytesIO):
            def readline(self, n=-1):
                if not 0 < n <= 6:
                    raise AssertionError("unbounded readline")
                return super().readline(n)
        rows = list(records(Source(b"x"*100 + b"\n0\n"), limit=4))
        self.assertEqual(rows[1].value, 0)

    def test_io_failure_is_not_record_rejection(self):
        class Broken(BytesIO):
            def readline(self, n=-1):
                raise OSError("read failed")
        with self.assertRaises(OSError):
            list(records(Broken()))

    def test_invalid_utf8_bom_and_cr(self):
        for body in (b'\xff\n', b'\xef\xbb\xbf{}\n', b'{\r}\n'):
            with self.subTest(body=body):
                self.assertIsNotNone(read(body)[0].issue)

    def test_profile_numbers_duplicates(self):
        for body in (b'NaN\n', b'1e400\n',
                     b'{"a":1,"a":2}\n', b'9'*310+b'\n'):
            with self.subTest(body=body):
                self.assertIsNotNone(read(body)[0].issue)

    def test_resume_number_and_offset(self):
        r = read(b"7\n", start=10, number=5)[0]
        self.assertEqual((r.number, r.start, r.end), (6,10,12))

    def test_gzip_roundtrip(self):
        compressed = gzip.compress(export(4), mtime=0)
        with gzip.GzipFile(fileobj=BytesIO(compressed)) as source:
            self.assertEqual([r.value for r in records(source)],
                             list(profiles(4)))

    def test_gzip_truncation_not_clean_eof(self):
        body = gzip.compress(export(4), mtime=0)[:-5]
        with gzip.GzipFile(fileobj=BytesIO(body)) as source:
            with self.assertRaises(EOFError):
                list(records(source))


class WriterTests(unittest.TestCase):
    def test_compact_utf8(self):
        self.assertEqual(encode_record({"text":"é\n"}),
                         '{"text":"é\\n"}\n'.encode())

    def test_writer_rejects_non_json_model(self):
        for value in ({1:"coerced"}, (1,2), float("nan"),
                      float("inf"), "\ud800", "a"*100):
            with self.subTest(value=repr(value)):
                out = BytesIO()
                with self.assertRaises(ValueError):
                    write_record(out, value, limit=10)
                self.assertEqual(out.getvalue(), b"")

    def test_cycle(self):
        value = []
        value.append(value)
        with self.assertRaises(ValueError):
            encode_record(value)

    def test_short_write_is_failure(self):
        class Short(BytesIO):
            def write(self, data):
                return super().write(data[:2])
        out = Short()
        with self.assertRaises(OSError):
            write_record(out, {"id":"a"})
        self.assertEqual(out.getvalue(), b'{"')

    def test_publish_replaces_complete_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"out.jsonl"
            path.write_bytes(b"previous\n")
            publish_export(path, profiles(3))
            self.assertEqual(path.read_bytes(), export(3))
            self.assertEqual(len(list(Path(d).iterdir())), 1)

    def test_publish_failure_preserves_destination(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"out.jsonl"
            path.write_bytes(b"previous\n")
            with self.assertRaises(ValueError):
                publish_export(path, [next(profiles(1)), float("nan")])
            self.assertEqual(path.read_bytes(), b"previous\n")
            self.assertEqual(len(list(Path(d).iterdir())), 1)


class CheckpointTests(unittest.TestCase):
    # tag::resume-test[]
    def test_stop_and_resume(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"export.jsonl"
            dbpath = Path(d)/"destination.db"
            path.write_bytes(export(4))
            self.assertEqual(import_path(path, dbpath, 2), 2)
            self.assertEqual(import_path(path, dbpath), 2)
            self.assertEqual(import_path(path, dbpath), 0)
            db = sqlite3.connect(dbpath)
            try:
                self.assertEqual(db.execute(
                    "SELECT count(*) FROM profiles").fetchone(), (4,))
                self.assertEqual(db.execute(
                    "SELECT byte_offset FROM progress").fetchone(),
                    (path.stat().st_size,))
            finally:
                db.close()
    # end::resume-test[]

    # tag::rollback-test[]
    def test_effect_and_checkpoint_rollback_together(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        def fail():
            raise RuntimeError("injected failure")
        with self.assertRaises(RuntimeError):
            import_export(BytesIO(export(1)), db,
                          after_insert=fail)
        self.assertEqual(db.execute(
            "SELECT count(*) FROM profiles").fetchone(), (0,))
        self.assertEqual(db.execute(
            "SELECT byte_offset FROM progress").fetchone(), (0,))
        self.assertEqual(import_export(BytesIO(export(1)), db), 1)
    # end::rollback-test[]

    def test_refuse_changed_source(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        import_export(BytesIO(export(2)), db, 1)
        with self.assertRaisesRegex(ValueError, "identity"):
            import_export(BytesIO(export(3)), db)

    def test_invalid_record_stops_after_prefix(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        body = export(1) + b"bad\n" + export(2)
        with self.assertRaises(ValueError):
            import_export(BytesIO(body), db)
        offset, n = db.execute(
            "SELECT byte_offset, record_number FROM progress"
        ).fetchone()
        self.assertEqual((offset,n), (len(export(1)),1))

    def test_partial_last_record_stops(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with self.assertRaisesRegex(ValueError, "unterminated"):
            import_export(BytesIO(export(1)[:-1]), db)
        self.assertEqual(db.execute(
            "SELECT count(*) FROM profiles").fetchone(), (0,))

    def test_duplicate_profile_cannot_advance(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with self.assertRaises(sqlite3.IntegrityError):
            import_export(BytesIO(export(1)*2), db)
        self.assertEqual(db.execute(
            "SELECT record_number FROM progress").fetchone(), (1,))

    def test_corrupt_checkpoint_offset(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        import_export(BytesIO(export(2)),db,1)
        with db:
            db.execute("UPDATE progress SET byte_offset=1")
        with self.assertRaisesRegex(ValueError,"boundary"):
            import_export(BytesIO(export(2)),db)


class WindowTests(unittest.TestCase):
    # tag::window-test[]
    def test_no_unbounded_lookahead(self):
        pulled = []
        def inputs():
            for i in range(10):
                pulled.append(i)
                yield i
        output = ordered_map(inputs(), lambda x: x*2,
                             workers=2, window=3)
        try:
            self.assertEqual(next(output), 0)
            self.assertEqual(len(pulled), 3)
            self.assertEqual(next(output), 2)
            self.assertEqual(len(pulled), 4)
            self.assertEqual(list(output), list(range(4,20,2)))
        finally:
            output.close()
    # end::window-test[]

    def test_order_with_out_of_order_completion(self):
        second = threading.Event()
        def transform(x):
            if x == 0 and not second.wait(2):
                raise TimeoutError("second task did not start")
            if x == 1:
                second.set()
            return x
        self.assertEqual(list(ordered_map(range(4), transform,
                                          workers=2, window=2)),
                         [0,1,2,3])

    def test_worker_error_stops_result_sequence(self):
        def transform(x):
            if x == 1:
                raise ValueError("bad transform")
            return x
        result = ordered_map(range(5), transform)
        self.assertEqual(next(result),0)
        with self.assertRaises(ValueError):
            next(result)

    def test_close_stops_admission(self):
        pulled = []
        def source():
            for i in range(100):
                pulled.append(i)
                yield i
        result = ordered_map(source(), lambda x:x, window=3)
        next(result)
        result.close()
        self.assertEqual(len(pulled),3)


class ComparisonTests(unittest.TestCase):
    def test_equivalent_corpus(self):
        with tempfile.TemporaryDirectory() as d:
            a,b = generate(Path(d), 10)
            self.assertEqual(array_count(a), (10,4))
            self.assertEqual(line_count(b), (10,4))

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_python_export_to_node_projection(self):
        program = Path(__file__).with_name("jsonl_project.mjs")
        result = subprocess.run(["node", str(program)],
                                input=export(10),
                                capture_output=True, check=True, timeout=5)
        rows = read(result.stdout, require_lf=True)
        self.assertTrue(all(r.issue is None for r in rows))
        self.assertEqual([r.value for r in rows],
                         [{"id": p["id"], "verified": p["verified"]}
                          for p in profiles(10)])

    def test_ordinary_loop(self):
        folder = Path(__file__).parent
        r = subprocess.run([sys.executable, "-B", "jsonl_simple.py"],
                           cwd=folder, capture_output=True, check=True)
        self.assertEqual(r.stdout.split(), [b"3"])

    def test_filter_reports_and_continues(self):
        output, seen = BytesIO(), []
        self.assertEqual(keep_verified(BytesIO(EXPORT), output, seen.append), (2, 2))
        self.assertEqual([r.value["id"] for r in read(output.getvalue())],
                         ["user-a", "user-e"])
        self.assertEqual([s.split(",")[0] for s in seen], ["line 2", "line 3"])

    def test_filter_reads_gzip(self):
        output = BytesIO()
        with gzip.open(BytesIO(gzip.compress(EXPORT)), "rb") as source:
            self.assertEqual(keep_verified(source, output, str), (2, 2))

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_ordinary_loop_in_node(self):
        r = subprocess.run(["node", "jsonl_readline.mjs"], timeout=10,
                           cwd=Path(__file__).parent, capture_output=True, check=True)
        self.assertEqual(r.stdout.split(), [b"3"])

    @unittest.skipUnless(shutil.which("jq"), "jq required")
    def test_jq_array_to_lines_and_back(self):
        array = b'[{"id":"user-a"},{"id":"user-b"}]'
        lines = subprocess.run(["jq", "-c", ".[]"], input=array, capture_output=True, check=True).stdout
        self.assertEqual(lines, b'{"id":"user-a"}\n{"id":"user-b"}\n')
        back = subprocess.run(["jq", "-s", "."], input=lines, capture_output=True, check=True).stdout
        self.assertEqual(json.loads(back), json.loads(array))

    @unittest.skipUnless(shutil.which("jq"), "jq required")
    def test_jq_fixed_status_summary(self):
        event_file = Path(__file__).with_name("profile_events.jsonl")
        filt = ('reduce inputs as $e ({"200":0,"400":0,"403":0}; '
                'if ($e.status == 200 or $e.status == 400 or '
                '$e.status == 403) then .[($e.status | tostring)] '
                '+= 1 else error("unexpected status") end)')
        r = subprocess.run(["jq", "-n", filt, str(event_file)],
                           capture_output=True, check=True)
        self.assertEqual(json.loads(r.stdout),
                         {"200": 2, "400": 2, "403": 1})

    @unittest.skipUnless(shutil.which("jq"), "jq required")
    def test_jq_structure_not_substring(self):
        body = (b'{"status":200,"message":"error"}\n'
                b'{"status":500,"message":"failed"}\n')
        r = subprocess.run(["jq","-c","select(.status >= 400)"],
                           input=body, capture_output=True, check=True)
        self.assertEqual(json.loads(r.stdout)["status"], 500)

    @unittest.skipUnless(shutil.which("jq"), "jq required")
    def test_jq_parses_values_not_lines(self):
        body = b'{"a":\n1}\n{"b":2} {"c":3}\n'
        r = subprocess.run(["jq","-c","."], input=body,
                           capture_output=True, check=True)
        self.assertEqual(len(r.stdout.splitlines()),3)
        self.assertTrue(all(x.issue for x in read(body)))

    @unittest.skipUnless(shutil.which("jq"), "jq required")
    def test_jq_stream_array_leaf_path(self):
        r = subprocess.run(["jq","--stream","-c",
                            'select(length == 2)'],
                           input=b'[{"id":"a"},{"id":"b"}]',
                           capture_output=True, check=True)
        self.assertEqual([json.loads(x) for x in r.stdout.splitlines()],
                         [[[0,"id"],"a"],[[1,"id"],"b"]])


if __name__ == "__main__":
    unittest.main()
