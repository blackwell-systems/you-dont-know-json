import json
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from threading import Barrier
import unittest
import tomllib

import hjson
import json5
import yaml

from config_formats import ConfigError, parse_config, stable_bytes
from config_lifecycle import DEFAULTS, Store, env_fragment, flag_fragment, resolve
from config_migrate import compare
from value_diff import differences


class ConfigFormats(unittest.TestCase):
    def test_five_notations_one_effective_value(self):
        root = Path(__file__).parent
        for kind in ("json", "json5", "hjson", "yaml", "toml"):
            with self.subTest(kind=kind):
                body = (root / f"config-specimen.{kind}").read_bytes()
                v = parse_config(kind, body)
                self.assertEqual(v, DEFAULTS)
                self.assertEqual(resolve([(kind, v)])[0], DEFAULTS)
                self.assertEqual(stable_bytes(v), stable_bytes(DEFAULTS))

    def test_strict_json_rejects_json5(self):
        body = b"{port: +8080,}"
        with self.assertRaises(ConfigError):
            parse_config("json", body)
        self.assertEqual(parse_config("json5", body), {"port": 8080})

    def test_json5_finite_extended_numbers(self):
        v = parse_config("json5", b"{hex:0x10, frac:.5, trailing:5.}")
        self.assertEqual(v, {"hex": 16, "frac": 0.5, "trailing": 5.0})

    def test_json5_nonfinite(self):
        self.assertEqual(json5.loads("{n:Infinity}")["n"], float("inf"))
        for text in (b"{n:Infinity}", b"{n:NaN}", b"{n:1e999}"):
            with self.subTest(text=text), self.assertRaises(ConfigError):
                parse_config("json5", text)

    def test_duplicate_rejected_by_all_five(self):
        cases = {"json": b'{"p":1,"p":2}', "json5": b"{p:1,p:2}",
                 "hjson": b"{p:1\np:2\n}", "yaml": b"p: 1\np: 2\n",
                 "toml": b"p = 1\np = 2\n"}
        for kind, body in cases.items():
            with self.subTest(kind=kind), self.assertRaises(ConfigError):
                parse_config(kind, body)

    def test_hjson_quoteless_comment_and_comma(self):
        self.assertEqual(parse_config("hjson", b"{n: text # note\n}"),
                         {"n": "text # note"})
        self.assertEqual(parse_config("hjson", b"{n: text,\n}"),
                         {"n": "text,"})
        self.assertEqual(parse_config("hjson", b'{n: "text" # note\n}'),
                         {"n": "text"})

    def test_hjson_literals_still_typed(self):
        self.assertEqual(parse_config("hjson", b"{a:true\nb:3\nc:null\n}"),
                         {"a": True, "b": 3, "c": None})

    def test_hjson_unterminated_comment_is_one_rejection(self):
        for source in (b"{/*", b"a: 1\n/* x"):
            with self.subTest(source), self.assertRaises(ConfigError):
                parse_config("hjson", source)

    def test_hjson_multiline(self):
        value = parse_config("hjson", b"{n:'''\n  one\n  two\n  '''\n}")
        self.assertEqual(value, {"n": "one\ntwo"})

    def test_yaml_resolver_observation(self):
        raw = yaml.safe_load("no: Norway\non: off\n")
        self.assertEqual(raw, {False: "Norway", True: False})
        with self.assertRaises(ConfigError):
            parse_config("yaml", b"no: Norway\n")
        self.assertEqual(parse_config("yaml", b"'no': Norway"), {"no": "Norway"})

    def test_yaml_numeric(self):
        actual = parse_config("yaml", b"version: 1.20\nport: 08080\nmask: 010")
        self.assertEqual(actual, {"version": 1.2, "port": "08080", "mask": 8})

    def test_yaml_literal_folded_chomping(self):
        text = b"a: |\n  one\n  two\nb: >-\n  one\n  two\n"
        self.assertEqual(parse_config("yaml", text),
                         {"a": "one\ntwo\n", "b": "one two"})

    def test_yaml_alias_graph(self):
        raw = yaml.safe_load("a: &a [1]\nb: *a")
        self.assertIs(raw["a"], raw["b"])
        for body in (b"a: &a [1]\nb: *a", b"a: &a [*a]", b"a: &x hi"):
            with self.subTest(body=body), self.assertRaises(ConfigError):
                parse_config("yaml", body)

    def test_yaml_merge_tag_and_multiple_docs_rejected(self):
        for body in (b"a: !!str 1", b"a: 1\n---\na: 2",
                     b"<<: {port: 1}", b"%YAML 1.2\n---\na: 1"):
            with self.subTest(body=body), self.assertRaises(ConfigError):
                parse_config("yaml", body)

    def test_yaml_native_date_disallowed(self):
        for body in (b"released: 2026-12-20", b"n: .nan"):
            with self.subTest(body=body), self.assertRaises(ConfigError):
                parse_config("yaml", body)

    def test_toml_dates_and_null(self):
        raw = tomllib.loads("day=2026-12-20")["day"]
        self.assertEqual(raw.isoformat(), "2026-12-20")
        for text in (b"day=2026-12-20", b"day=null", b"n=inf"):
            with self.subTest(text=text), self.assertRaises(ConfigError):
                parse_config("toml", text)

    def test_toml_dotted_and_quoted_key(self):
        actual = parse_config("toml", b'a.b=1\n"a.b"=2')
        self.assertEqual(actual, {"a": {"b": 1}, "a.b": 2})

    def test_toml_table_redefinition(self):
        with self.assertRaises(ConfigError):
            parse_config("toml", b"[a]\nb=1\n[a]\nc=2")

    def test_invalid_root_and_invalid_utf8(self):
        for body in (b"[]", b"null", b"\xff", b'{"x":"\\ud800"}'):
            with self.subTest(body=body), self.assertRaises(ConfigError):
                parse_config("json", body)

    def test_size_depth_node_integer_limits(self):
        deep = b'{"a":' + b"[" * 40 + b"0" + b"]" * 40 + b"}"
        large = b'{"a":[' + b"0," * 4096 + b"0]}"
        for body in (b" " * 32769, deep, large, b'{"x":9007199254740992}'):
            with self.subTest(length=len(body)), self.assertRaises(ConfigError):
                parse_config("json", body)


class PrintedPrograms(unittest.TestCase):
    def test_yaml_table(self):
        done = subprocess.run([sys.executable, "-B", "yaml_two_ways.py"], check=True,
                              cwd=Path(__file__).parent, capture_output=True, text=True)
        self.assertEqual(done.stdout.splitlines(), [
            "country False", "mask 8", "port '08080'", "mode 493", "time 1342",
            "released datetime.date(2026, 12, 20)", "version 1.2"])

    def test_an_absent_flag_changes_nothing(self):
        self.assertEqual(flag_fragment([]), {})
        self.assertEqual(flag_fragment(["--workers", "6", "--log-level", "warn"]),
                         {"worker": {"concurrency": 6}, "log": {"level": "warn"}})
        layers = [("defaults", DEFAULTS), ("flags", flag_fragment([]))]
        self.assertEqual(resolve(layers)[0], DEFAULTS)

    def test_printed_block_strings_and_tables(self):
        self.assertEqual(yaml.safe_load("literal: |\n  one\n  two\nfolded: >-\n  one\n  two\n"),
                         {"literal": "one\ntwo\n", "folded": "one two"})
        text = '[[queue]]\nname = "profiles"\n[[queue]]\nname = "exports"\nlimit = 2\n'
        self.assertEqual(len(tomllib.loads(text)["queue"]), 2)

    def test_faithful_translation_has_no_difference(self):
        self.assertEqual(compare("yaml", b"server:\n  timeout_ms: 10000\nlog:\n  note: null\n"), ([], []))
        self.assertEqual(list(differences({"a": 1}, {"a": True})), [("/a", 1, True)])
        self.assertEqual(list(differences({"a": [1, {"n": 1}]}, {"a": [True, {"n": 1.0}]})),
                         [("/a/0", 1, True), ("/a/1/n", 1, 1.0)])
        self.assertEqual(list(differences([1], [1, 2])), [("", [1], [1, 2])])


class ConfigLifecycle(unittest.TestCase):
    def setUp(self):
        self.base = [("defaults", deepcopy(DEFAULTS))]

    def test_defaults(self):
        value, origins = resolve(self.base)
        self.assertEqual(value, DEFAULTS)
        self.assertEqual(origins[("server", "timeout_ms")], "defaults")

    def test_precedence_provenance_and_array_replacement(self):
        layers = self.base + [
            ("file", {"server": {"port": 9090}, "worker": {"queues": ["exports"]}}),
            ("env", env_fragment({"SOCIALDEV_PORT": "9443"})),
            ("flags", {"server": {"port": 8443}, "log": {"note": None}}),
        ]
        v, origins = resolve(layers)
        self.assertEqual(v["server"], {"port": 8443, "timeout_ms": 1000})
        self.assertEqual(v["worker"]["queues"], ["exports"])
        self.assertIsNone(v["log"]["note"])
        self.assertEqual(origins[("server", "port")], "flags")
        self.assertEqual(origins[("worker", "queues")], "file")
        self.assertEqual(origins[("log", "note")], "flags")

    def test_omission_retains_default(self):
        v, _ = resolve(self.base + [("file", {"log": {"level": "warn"}})])
        self.assertEqual(v["log"]["note"], "local development")

    def test_invalid_fragment_not_masked_by_override(self):
        with self.assertRaises(ConfigError):
            resolve(self.base + [("file", {"server": {"port": "8080"}}),
                                 ("env", {"server": {"port": 9000}})])

    def test_unknown_key_and_secret_inline_rejected(self):
        for patch in ({"server": {"porrt": 9}},
                      {"security": {"credential_ref": "inline-test"}},
                      {"security": {"password": "inline-test"}}):
            with self.subTest(patch=patch), self.assertRaises(ConfigError):
                resolve(self.base + [("file", patch)])

    def test_exact_integer_policy(self):
        for port in (True, 8080.0, "8080", 0, 65536):
            with self.subTest(port=port), self.assertRaises(ConfigError):
                resolve(self.base + [("file", {"server": {"port": port}})])

    def test_required_final_fields(self):
        with self.assertRaises(ConfigError):
            resolve([("partial", {"version": 1})])

    def test_cross_field_after_merge(self):
        with self.assertRaises(ConfigError):
            resolve(self.base + [("file", {"worker": {"concurrency": 12}})])
        v, _ = resolve(self.base + [("file", {"worker": {"concurrency": 12}}),
                                    ("flags", {"worker": {"max_pending": 16}})])
        self.assertEqual(v["worker"]["max_pending"], 16)

    def test_environment_allowlist_and_typed_values(self):
        self.assertEqual(env_fragment({"SOCIALDEV_PORT": "09090", "HOME": "/x"}),
                         {"server": {"port": 9090}})
        for env in ({"SOCIALDEV_PORT": ""}, {"SOCIALDEV_PORT": "1e3"},
                    {"SOCIALDEV_PORT": " 9"}, {"SOCIALDEV_PRTO": "9"}):
            with self.subTest(env=env), self.assertRaises(ConfigError):
                env_fragment(env)

    def test_null_not_deletion_and_not_universal(self):
        with self.assertRaises(ConfigError):
            resolve(self.base + [("file", {"server": {"port": None}})])

    def test_array_not_merged_and_must_validate(self):
        for q in ([], ["profiles", "profiles"], ["unknown"]):
            with self.subTest(q=q), self.assertRaises(ConfigError):
                resolve(self.base + [("file", {"worker": {"queues": q}})])

    def test_source_and_read_snapshot_are_independent(self):
        store = Store(self.base)
        current = store.active()
        self.base[0][1]["server"]["port"] = 9000
        value = current.value()
        value["server"]["port"] = 4000
        self.assertEqual(store.active().value()["server"]["port"], 8080)

    def test_valid_reload_advances_generation_and_fingerprint(self):
        store = Store(self.base)
        old = store.active()
        new = store.reload(self.base + [("file", {"server": {"port": 9090}})], 0)
        self.assertEqual(new.generation, 1)
        self.assertNotEqual(old.fingerprint, new.fingerprint)
        self.assertEqual(old.value()["server"]["port"], 8080)
        self.assertEqual(new.value()["server"]["port"], 9090)

    def test_invalid_reload_preserves_entire_snapshot(self):
        store = Store(self.base)
        old = store.active()
        with self.assertRaises(ConfigError):
            store.reload(self.base + [("file", {"worker": {"concurrency": 12}})], 0)
        self.assertIs(old, store.active())

    def test_stale_candidate_never_overwrites(self):
        store = Store(self.base)
        first = store.reload(self.base + [("file", {"server": {"port": 9000}})], 0)
        with self.assertRaises(ConfigError):
            store.reload(self.base, 0)
        self.assertIs(first, store.active())

    def test_competing_writers_one_publication(self):
        store = Store(self.base)
        barrier = Barrier(2)

        def attempt(port):
            barrier.wait()
            try:
                return store.reload(self.base + [("file", {"server": {"port": port}})], 0)
            except ConfigError:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, [9000, 9001]))
        accepted = [r for r in results if r is not None]
        self.assertEqual(len(accepted), 1)
        self.assertIs(store.active(), accepted[0])

    def test_equal_values_across_sources_equal_fingerprint(self):
        a = Store(self.base).active()
        b = Store([("other-source", deepcopy(DEFAULTS))]).active()
        self.assertEqual(a.data, b.data)
        self.assertEqual(a.fingerprint, b.fingerprint)
        self.assertNotEqual(a.provenance, b.provenance)
