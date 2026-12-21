"""Chapter 13 experiments: property, contract, mutation and parser tests."""
from copy import deepcopy
import io
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from hypothesis import given, settings, strategies as st
from jsonschema import Draft202012Validator

from api_server import API, loopback
from jsonl_records import decode_payload, encode_record, records
from pipeline_event import SCHEMAS, Rejected, effect_bytes, event, normalize
from pipeline_store import connect, ingest, report
from testing_contract import (ContractFailure, consume_profile, fetch_username,
                              schema_witnesses, witness_results)

IDENTIFIER = st.text(alphabet="abcdef0123456789_-", min_size=1, max_size=12)
SCALAR = st.one_of(st.none(), st.booleans(), st.integers(-100000, 100000),
                   st.text(st.characters(blacklist_categories=("Cs",)),
                           max_size=30))
JSON_VALUE = st.recursive(
    SCALAR,
    lambda child: st.one_of(st.lists(child, max_size=4),
                            st.dictionaries(st.text(
                                st.characters(blacklist_categories=("Cs",)),
                                max_size=6), child, max_size=4)),
    max_leaves=12)


def same_model(left, right):
    """Python's bool is an int subclass, so compare concrete types too."""
    if type(left) is not type(right):
        return False
    if type(left) is list:
        return len(left) == len(right) and all(
            same_model(a, b) for a, b in zip(left, right))
    if type(left) is dict:
        return left.keys() == right.keys() and all(
            same_model(left[k], right[k]) for k in left)
    return left == right


class GeneratedProperties(unittest.TestCase):
    # tag::versions-property[]
    @settings(max_examples=100, derandomize=True, deadline=None)
    @given(IDENTIFIER, IDENTIFIER, st.integers(0, 4102444800),
           st.integers(1, 1000))
    def test_versions_share_effect(self, eid, profile, seconds, views):
        first = event(eid, seconds, views, profile, v=1)
        second = event(eid, seconds, views, profile, v=2)
        self.assertTrue(SCHEMAS[1].is_valid(first))
        self.assertTrue(SCHEMAS[2].is_valid(second))
        self.assertEqual(effect_bytes(normalize(first)),
                         effect_bytes(normalize(second)))
    # end::versions-property[]

    @settings(max_examples=80, derandomize=True, deadline=None)
    @given(IDENTIFIER, st.integers(1, 1000))
    def test_unknown_top_level_member_is_rejected(self, eid, views):
        candidate = event(eid, views=views) | {"unexpected": True}
        with self.assertRaises(Rejected):
            normalize(candidate)

    # tag::replay-property[]
    @settings(max_examples=50, derandomize=True, deadline=None)
    @given(IDENTIFIER, st.integers(1, 1000))
    def test_replay_one_effect(self, eid, views):
        a = event(eid, seconds=5, views=views, v=1)
        b = event(eid, seconds=5, views=views, v=2)
        source = io.BytesIO(encode_record(a) + encode_record(b))
        db = connect(":memory:")
        try:
            ingest(db, "source", source)
            result = report(db, "source")
            self.assertEqual((result["applied"], result["duplicate"]),
                             (1, 1))
            self.assertEqual(db.execute(
                "SELECT views FROM windows").fetchone()[0], views)
        finally:
            db.close()
    # end::replay-property[]

    @settings(max_examples=40, derandomize=True, deadline=None)
    @given(IDENTIFIER, st.integers(1, 999))
    def test_conflicting_replay_has_no_second_effect(self, eid, views):
        a = event(eid, seconds=5, views=views)
        b = event(eid, seconds=5, views=views + 1, v=2)
        source = io.BytesIO(encode_record(a) + encode_record(b))
        db = connect(":memory:")
        try:
            ingest(db, "source", source)
            result = report(db, "source")
            self.assertEqual((result["applied"], result["quarantined"]),
                             (1, 1))
            self.assertEqual(db.execute(
                "SELECT views FROM windows").fetchone()[0], views)
        finally:
            db.close()

    @settings(max_examples=35, derandomize=True, deadline=None)
    @given(st.lists(st.tuples(st.integers(1, 1000), st.booleans()),
                    min_size=1, max_size=8))
    def test_resume_at_each_record_preserves_effects(self, choices):
        source, expected_total, expected_duplicates = [], 0, 0
        prefix = []
        for index, (views, repeat) in enumerate(choices):
            eid = f"e{index}"
            source.append(event(eid, seconds=5, views=views, v=1))
            expected_total += views
            prefix.append((expected_total, expected_duplicates))
            if repeat:
                source.append(event(eid, seconds=5, views=views, v=2))
                expected_duplicates += 1
                prefix.append((expected_total, expected_duplicates))
        raw = b"".join(encode_record(value) for value in source)
        db = connect(":memory:")
        try:
            for number, (total, duplicates) in enumerate(prefix, 1):
                ingest(db, "source", io.BytesIO(raw), limit=1)
                progress = report(db, "source")
                self.assertEqual(progress["handled"], number)
                self.assertEqual(progress["duplicate"], duplicates)
                self.assertEqual(db.execute(
                    "SELECT views FROM windows").fetchone()[0], total)
            ingest(db, "source", io.BytesIO(raw), limit=1)
            self.assertTrue(report(db, "source")["complete"])
        finally:
            db.close()

    @settings(max_examples=100, derandomize=True, deadline=None)
    @given(JSON_VALUE)
    def test_record_roundtrip_for_selected_model(self, value):
        raw = encode_record(value)
        found = list(records(io.BytesIO(raw), require_lf=True))
        self.assertEqual(len(found), 1)
        self.assertIsNone(found[0].issue)
        self.assertTrue(same_model(found[0].value, value))
        self.assertEqual(found[0].end, len(raw))

    # tag::byte-property[]
    @settings(max_examples=150, derandomize=True, deadline=None)
    @given(st.binary(max_size=128))
    def test_bounded_bytes_reject_or_roundtrip(self, raw):
        try:
            value = decode_payload(raw)
        except (ValueError, RecursionError):
            return
        encoded = json.dumps(value, allow_nan=False,
                             ensure_ascii=True).encode("ascii")
        self.assertTrue(same_model(value, decode_payload(encoded)))
    # end::byte-property[]


class SchemaMutations(unittest.TestCase):
    def test_boundary_witnesses_distinguish_weakened_schemas(self):
        self.assertEqual(witness_results(), [
            ("zero views", False, True), ("missing views", False, True)])

    def test_one_valid_example_cannot_kill_either_mutant(self):
        valid = event("e", views=1)
        for name, mutant, _ in schema_witnesses():
            with self.subTest(name=name):
                self.assertTrue(SCHEMAS[1].is_valid(valid))
                self.assertTrue(Draft202012Validator(mutant).is_valid(valid))


class ConsumerContract(unittest.TestCase):
    def test_actual_loopback_provider_and_consumer(self):
        with loopback(API(verifier=None)) as port:
            self.assertEqual(fetch_username(port, "user-a"), "alice")

    def test_consumer_accepts_unneeded_additive_field(self):
        body = b'{"id":"user-a","username":"alice","extra":42}'
        self.assertEqual(consume_profile(200, {"Content-Type":
                         "application/json"}, body, "user-a"), "alice")

    def test_missing_consumer_data_fails(self):
        for body in (b'{"id":"user-a"}',
                     b'{"id":"user-b","username":"bob"}',
                     b'{"id":"user-a","username":5}'):
            with self.subTest(body=body), self.assertRaises(ContractFailure):
                consume_profile(200, {"Content-Type":"application/json"},
                                body, "user-a")

    def test_bad_status_media_or_invalid_json_fails(self):
        cases = [(500, "application/json", b'{}'),
                 (200, "text/plain", b'{}'),
                 (200, "application/json", b'{bad')]
        for status, media, body in cases:
            with self.subTest(status=status, media=media), self.assertRaises(
                    ContractFailure):
                consume_profile(status, {"Content-Type": media}, body, "user-a")

    def test_duplicate_member_fails_selected_consumer_policy(self):
        body = b'{"id":"user-a","username":"a","username":"b"}'
        with self.assertRaises(ContractFailure):
            consume_profile(200, {"Content-Type":"application/json"},
                            body, "user-a")


@unittest.skipUnless(shutil.which("node"), "Node.js required")
class Differential(unittest.TestCase):
    @staticmethod
    def node(raw):
        script = Path(__file__).with_name("testing_decoder.mjs")
        proc = subprocess.run(["node", str(script)], input=raw, check=True,
                              stdout=subprocess.PIPE, timeout=4)
        return json.loads(proc.stdout)

    def test_shared_integer_and_unicode_sample(self):
        raw = '{"n":9007199254740991,"name":"é","ok":true}'.encode()
        self.assertTrue(same_model(json.loads(raw), self.node(raw)["value"]))

    def test_large_integer_difference_is_observed(self):
        raw = b'{"n":9007199254740993}'
        self.assertEqual(json.loads(raw)["n"], 9007199254740993)
        self.assertEqual(self.node(raw)["value"]["n"], 9007199254740992)

    def test_duplicate_policy_difference_is_observed(self):
        raw = b'{"id":1,"id":2}'
        with self.assertRaises(ValueError):
            decode_payload(raw)
        self.assertEqual(self.node(raw)["value"]["id"], 2)

    def test_both_reject_incomplete_text(self):
        raw = b'{"id":'
        with self.assertRaises(ValueError):
            decode_payload(raw)
        self.assertEqual(self.node(raw), {"ok": False})
