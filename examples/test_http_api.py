import gzip
import json
import shutil
import subprocess
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection

import bio_server
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from api_negotiation import choose_media, choose_coding, HeaderError, MSGPACK
from api_pages import (CursorError, issue_cursor, keyset, offset_page,
                       read_cursor, sort_key)
from api_server import API, loopback
from api_state import Accounts, ApiFault, TokenBuckets
from security_tokens import TYPE, Verifier, claims_for, mint
from wire_formats import unpack

PUBLIC = "/v1/users/user-a"
BIO = PUBLIC + "/bio"


class Negotiation(unittest.TestCase):
    def test_media_defaults_and_order(self):
        self.assertEqual(choose_media(None), "application/json")
        self.assertEqual(choose_media("application/*"), "application/json")
        self.assertEqual(choose_media("application/json;q=0.3, "
                                     "application/vnd.msgpack;q=0.7"), MSGPACK)

    def test_specific_exclusion_beats_wildcard(self):
        self.assertEqual(choose_media("application/json;q=0,*/*;q=1"), MSGPACK)
        self.assertIsNone(choose_media("application/json;q=0,application/*;q=0"))

    def test_quality_syntax(self):
        for value in ("application/json;q=1.01", "application/json;q=0.1234",
                      "application/json;profile=x", "application/json;q=NaN",
                      "application/json,application/json"):
            with self.subTest(value=value), self.assertRaises(HeaderError):
                choose_media(value)

    def test_coding_selection(self):
        for raw, expected in [(None, "identity"), ("", "identity"),
                              ("gzip", "gzip"), ("gzip;q=0.1", "identity"),
                              ("gzip;q=0,*;q=0", None),
                              ("*;q=0,identity;q=1", "identity"),
                              ("identity;q=0,gzip", "gzip")]:
            with self.subTest(raw=raw):
                self.assertEqual(choose_coding(raw), expected)


class PagingAndQuota(unittest.TestCase):
    def test_offset_shift_on_insert(self):
        rows = Accounts().records()
        first = offset_page(rows, 2, 0)
        self.assertEqual([r["id"] for r in first], ["user-a", "user-b"])
        rows.append({"id": "user-z", "order": 5, "username": "zoe"})
        self.assertEqual([r["id"] for r in offset_page(rows, 2, 2)],
                         ["user-b", "user-c"])
        follow, _ = keyset(rows, "", 2, sort_key(first[-1]))
        self.assertEqual([r["id"] for r in follow], ["user-c", "user-d"])

    def test_offset_shift_on_delete(self):
        rows = Accounts().records()
        first = offset_page(rows, 2, 0)
        rows = [r for r in rows if r["id"] != "user-a"]
        self.assertEqual([r["id"] for r in offset_page(rows, 2, 2)], ["user-d"])
        follow, _ = keyset(rows, "", 2, sort_key(first[-1]))
        self.assertEqual([r["id"] for r in follow], ["user-c", "user-d"])

    def test_cursor_for_another_query(self):
        token = issue_cursor(b"k" * 32, "a", 2, (10, "user-a"))
        with self.assertRaisesRegex(CursorError, "does not match query"):
            read_cursor(b"k" * 32, token, "b", 2)

    def test_live_keyset_not_snapshot(self):
        rows = Accounts().records()
        _, after = keyset(rows, "", 2)
        rows.append({"id": "user-z", "order": 25, "username": "zoe"})
        next_rows, _ = keyset(rows, "", 2, after)
        self.assertEqual([r["id"] for r in next_rows], ["user-c", "user-z"])

    def test_bucket_partition_refill_and_burst(self):
        b = TokenBuckets(2, 0.5)
        self.assertEqual([b.admit("a", 0) for _ in range(3)], [0, 0, 2])
        self.assertEqual(b.admit("b", 0), 0)
        self.assertEqual(b.admit("a", 1), 1)
        self.assertEqual(b.admit("a", 2), 0)
        self.assertEqual([b.admit("a", 100) for _ in range(3)], [0, 0, 2])

    def test_bucket_accepts_late_arrival(self):
        b = TokenBuckets(2, 1)
        self.assertEqual(b.admit("a", 5), 0)
        self.assertEqual(b.admit("a", 4), 0)
        self.assertEqual(b.admit("a", 5), 1)

    def test_bucket_concurrency(self):
        b = TokenBuckets(3, 1)
        barrier = threading.Barrier(8)
        def attempt(_):
            barrier.wait()
            return b.admit("a", 0)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(attempt, range(8)))
        self.assertEqual(results.count(0), 3)
        self.assertEqual(results.count(1), 5)


class LoopbackHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.verifier = Verifier({"demo": cls.key.public_key()})
        cls.token = mint(cls.key, "demo", "user-a", "profile:read profile:write")
        cls.readonly = mint(cls.key, "demo", "user-a", "profile:read")
        cls.other = mint(cls.key, "demo", "user-b", "profile:read profile:write")

    def setUp(self):
        self.now = 0
        self.api = API(self.verifier, clock=lambda: self.now)
        self.context = loopback(self.api)
        self.port = self.context.__enter__()
        self.addCleanup(self.context.__exit__, None, None, None)

    def req(self, method, target, body=None, headers=None):
        c = HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            c.request(method, target, body, headers or {})
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            c.close()

    def auth(self, token=None):
        return {"Authorization": "Bearer " + (self.token if token is None else token)}

    def tag(self):
        status, fields, body = self.req("GET", BIO, headers=self.auth())
        self.assertEqual(status, 200)
        return fields["ETag"]

    def write(self, method="PUT", body=b'{"bio":"new"}', tag=None,
              media=None, token=None, extra=None):
        headers = {**self.auth(token),
                   "Content-Type": media or "application/json"}
        if tag is not None:
            headers["If-Match"] = tag
        headers.update(extra or {})
        return self.req(method, BIO, body, headers)

    def assert_problem(self, answer, status, code):
        self.assertEqual(answer[0], status)
        self.assertEqual(answer[1]["Content-Type"], "application/problem+json")
        self.assertEqual(answer[1]["Cache-Control"], "no-store")
        detail = json.loads(answer[2])
        self.assertEqual(detail["status"], status)
        self.assertEqual(detail["type"], "https://errors.example.test/" + code)
        return detail

    def test_public_projection(self):
        s, h, b = self.req("GET", PUBLIC)
        self.assertEqual(s, 200)
        self.assertEqual(h["Content-Type"], "application/json")
        self.assertEqual(json.loads(b), {"id": "user-a", "username": "alice",
                                         "bio": None})
        self.assertEqual(h["Cache-Control"], "public, max-age=0")

    def test_actual_binary_and_compression_variants(self):
        a = self.req("GET", PUBLIC)
        b = self.req("GET", PUBLIC, headers={"Accept": MSGPACK})
        c = self.req("GET", PUBLIC, headers={"Accept": MSGPACK,
                                             "Accept-Encoding": "gzip"})
        self.assertEqual(json.loads(a[2]), unpack(b[2]))
        self.assertEqual(json.loads(a[2]), unpack(gzip.decompress(c[2])))
        self.assertEqual(c[1]["Content-Encoding"], "gzip")
        self.assertEqual(c[1]["Vary"], "Accept, Accept-Encoding")
        self.assertEqual(len({x[1]["ETag"] for x in (a,b,c)}), 3)

    def test_quality_and_not_acceptable(self):
        s,h,b = self.req("GET", PUBLIC, headers={
            "Accept": "application/json;q=0, application/*;q=1"})
        self.assertEqual((s,h["Content-Type"]), (200,MSGPACK))
        self.assert_problem(self.req("GET", PUBLIC, headers={"Accept":"text/plain"}),
                            406, "not-acceptable")
        self.assert_problem(self.req("GET", PUBLIC, headers={
            "Accept-Encoding":"identity;q=0,gzip;q=0"}), 406, "not-acceptable")

    def test_invalid_preference(self):
        self.assert_problem(self.req("GET", PUBLIC, headers={
            "Accept": "application/json;q=2"}), 400, "request")

    def test_conditional_weak_and_wildcard_read(self):
        _, h, _ = self.req("GET", PUBLIC)
        for field in (h["ETag"], "W/"+h["ETag"], "*",
                      '"'+"0"*64+'", W/'+h["ETag"]):
            status, rh, data = self.req("GET", PUBLIC, headers={"If-None-Match":field})
            self.assertEqual((status,data),(304,b""))
            self.assertEqual(rh["ETag"], h["ETag"])
            self.assertEqual(rh["Vary"], "Accept, Accept-Encoding")
            self.assertNotIn("Content-Length",rh)

    def test_json_validator_not_valid_for_binary(self):
        _, h, _ = self.req("GET", PUBLIC)
        self.assertEqual(self.req("GET", PUBLIC, headers={
            "If-None-Match": h["ETag"], "Accept": MSGPACK})[0], 200)

    def test_head_same_selected_length_no_body(self):
        get = self.req("GET", PUBLIC, headers={"Accept-Encoding":"gzip"})
        head = self.req("HEAD", PUBLIC, headers={"Accept-Encoding":"gzip"})
        self.assertEqual((head[0],head[2]), (200,b""))
        for key in ("ETag","Content-Type","Content-Encoding","Content-Length","Vary"):
            self.assertEqual(get[1][key],head[1][key])

    def test_options_and_method(self):
        s,h,b = self.req("OPTIONS", BIO)
        self.assertEqual((s,b),(204,b""))
        self.assertIn("PATCH",h["Allow"])
        self.assertIn("application/merge-patch+json",h["Accept-Patch"])
        self.assertNotIn("Content-Length",h)
        self.assert_problem(self.req("DELETE", PUBLIC),405,"method")

    def test_target_that_is_not_a_uri(self):
        with self.assertRaises(ApiFault) as caught:
            self.api.dispatch("GET", "http://[/v1/users", {}, b"")
        self.assertEqual((caught.exception.status, caught.exception.code), (400, "target"))

    def test_resource_missing(self):
        self.assert_problem(self.req("GET","/v1/users/user-z"),404,"not-found")

    def test_authentication_challenge(self):
        s,h,b = self.req("GET",BIO)
        self.assert_problem((s,h,b),401,"unauthenticated")
        self.assertTrue(h["WWW-Authenticate"].startswith("Bearer "))
        self.assert_problem(self.req("GET",BIO,headers=self.auth("bad")),
                            401,"unauthenticated")

    def test_wrong_subject_and_scope(self):
        self.assert_problem(self.req("GET", BIO, headers=self.auth(self.other)),
                            403,"forbidden")
        self.assert_problem(self.write(tag=self.tag(), token=self.readonly),
                            403,"forbidden")
        self.assertIsNone(self.api.accounts.row("user-a")["bio"])

    def test_private_representation(self):
        s,h,b = self.req("GET", BIO, headers=self.auth())
        self.assertEqual(h["Cache-Control"],"no-store")
        self.assertEqual(json.loads(b),{"bio":None})
        self.assert_problem(self.req("GET",BIO,headers={**self.auth(),"Accept":MSGPACK}),
                            406,"not-acceptable")

    def test_precondition_required_and_weak_not_admitted(self):
        self.assert_problem(self.write(),428,"precondition-required")
        self.assert_problem(self.write(tag="W/"+self.tag()),400,"validator-profile")
        self.assert_problem(self.write(tag="*"),400,"validator-profile")

    def test_put_stale_retry_and_public_read(self):
        old = self.tag()
        s,h,b = self.write(tag=old)
        self.assertEqual((s,b),(204,b""))
        self.assertNotIn("ETag",h)
        self.assertNotIn("Content-Length",h)
        self.assert_problem(self.write(tag=old),412,"stale")
        self.assertEqual(json.loads(self.req("GET",PUBLIC)[2])["bio"],"new")
        self.assertEqual(self.api.accounts.row("user-a")["revision"],1)

    # tag::unsigned-token[]
    def test_unsigned_token_changes_nothing(self):
        tag = self.tag()
        before = dict(self.api.accounts.row("user-a"))
        claims = claims_for("user-a", "profile:read profile:write")
        forged = jwt.encode(claims, None, algorithm="none",
                            headers={"kid": "demo", "typ": TYPE})

        response = self.write(tag=tag, token=forged)

        self.assert_problem(response, 401, "unauthenticated")
        self.assertEqual(self.api.accounts.row("user-a"), before)
    # end::unsigned-token[]

    def test_representation_tag_not_edit_tag(self):
        h = self.req("GET",PUBLIC)[1]
        self.assert_problem(self.write(tag=h["ETag"]),412,"stale")

    def test_noop_and_aba(self):
        t0 = self.tag()
        self.assertEqual(self.write(tag=t0,body=b'{"bio":null}')[0],204)
        self.assertEqual(self.tag(),t0)
        self.assertEqual(self.write(tag=t0)[0],204)
        self.assertEqual(self.write(tag=self.tag(),body=b'{"bio":null}')[0],204)
        self.assertNotEqual(self.tag(),t0)
        self.assert_problem(self.write(tag=t0),412,"stale")

    def test_media_type_case_is_ignored(self):
        self.assertEqual(self.write(tag=self.tag(),
                                    media="Application/JSON")[0], 204)

    def test_bad_media_and_compressed_request(self):
        tag = self.tag()
        self.assert_problem(self.write(tag=tag,media="text/plain"),415,"unsupported-media")
        self.assert_problem(self.write(tag=tag,extra={"Content-Encoding":"gzip"}),
                            415,"unsupported-media")

    def test_invalid_json_and_duplicate(self):
        for body in (b'{"bio":',b'{"bio":null,"bio":"x"}',b'{"bio":\xff}'):
            self.assert_problem(self.write(tag=self.tag(),body=body),
                                400,"malformed-json")
        self.assertEqual(self.api.accounts.row("user-a")["revision"],0)

    def test_invalid_field_and_unicode(self):
        for body in (b'{"bio":null,"verified":true}', b'{"bio":4}',
                     b'{}',b'{"bio":"\\ud800"}'):
            detail = self.assert_problem(self.write(tag=self.tag(),body=body),
                                         422,"invalid-update")
            self.assertEqual(detail["errors"][0]["code"],"invalid-biography")

    def test_body_bound(self):
        self.assert_problem(self.write(tag=self.tag(),body=b"x"*2049),
                            413,"size")

    def test_patch_test_and_replace(self):
        body = b'[{"op":"test","path":"/bio","value":null},' \
               b'{"op":"replace","path":"/bio","value":"updated"}]'
        self.assertEqual(self.write("PATCH",body,self.tag(),
                                    "application/json-patch+json")[0],204)
        self.assertEqual(self.api.accounts.row("user-a")["bio"],"updated")

    def test_patch_failure_atomic(self):
        body = b'[{"op":"replace","path":"/bio","value":"updated"},' \
               b'{"op":"test","path":"/bio","value":"wrong"}]'
        self.assert_problem(self.write("PATCH",body,self.tag(),
                            "application/json-patch+json"),409,"patch-test")
        self.assertIsNone(self.api.accounts.row("user-a")["bio"])
        self.assertEqual(self.api.accounts.row("user-a")["revision"],0)

    def test_patch_other_path_or_remove_rejected(self):
        for body in (b'[{"op":"replace","path":"/email","value":"x"}]',
                     b'[{"op":"remove","path":"/bio"}]'):
            self.assert_problem(self.write("PATCH",body,self.tag(),
                                "application/json-patch+json"),422,"invalid-update")

    def test_merge_patch_assign_and_null_deletion(self):
        tag = self.tag()
        self.assertEqual(self.write("PATCH",b'{"bio":"x"}',tag,
                                    "application/merge-patch+json")[0],204)
        self.assert_problem(self.write("PATCH",b'{"bio":null}',self.tag(),
                                        "application/merge-patch+json"),
                            422,"invalid-update")
        self.assertEqual(self.api.accounts.row("user-a")["bio"],"x")
        self.assertEqual(self.write("PUT",b'{"bio":null}',self.tag())[0],204)

    def test_empty_merge_patch_no_change(self):
        tag = self.tag()
        self.assertEqual(self.write("PATCH",b'{}',tag,
                                    "application/merge-patch+json")[0],204)
        self.assertEqual(self.tag(),tag)

    # tag::same-version[]
    def test_two_edits_from_one_version(self):
        tag = self.tag()
        start = threading.Barrier(2)

        def attempt(text):
            body = json.dumps({"bio": text}).encode()
            start.wait()
            return self.write(body=body, tag=tag)[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(attempt, ["one", "two"]))

        self.assertEqual(sorted(statuses), [204, 412])
        winner = ["one", "two"][statuses.index(204)]
        account = self.api.accounts.row("user-a")
        self.assertEqual((account["bio"], account["revision"]), (winner, 1))
    # end::same-version[]

    def test_real_page_traversal_tie_break(self):
        s,h,b = self.req("GET","/v1/users?limit=2")
        first = json.loads(b)
        self.assertEqual([x["id"] for x in first["items"]],["user-a","user-b"])
        self.assertEqual(h["Link"],f'<{first["next"]}>; rel="next"')
        s,h,b = self.req("GET",first["next"])
        second = json.loads(b)
        self.assertEqual([x["id"] for x in second["items"]],["user-c","user-d"])
        self.assertIsNone(second["next"])
        self.assertNotIn("Link",h)

    def test_cursor_tampering_changed_query_and_limit(self):
        nxt = json.loads(self.req("GET","/v1/users?limit=2")[2])["next"]
        for url in (nxt[:-1]+("a" if nxt[-1]!="a" else "b"),
                    nxt.replace("prefix=&","prefix=a&"),
                    nxt.replace("limit=2","limit=3")):
            self.assert_problem(self.req("GET",url),400,"query")

    def test_query_constraints(self):
        for query in ("limit=0","limit=20","limit=1&limit=2","foo=1","prefix=123"):
            self.assert_problem(self.req("GET","/v1/users?"+query),400,"query")

    def test_quota_response_and_refill(self):
        self.api.limiter = TokenBuckets(1, 0.5)
        self.assertEqual(self.write(tag=self.tag())[0],204)
        denied = self.write(tag=self.tag(),body=b'{"bio":"again"}')
        self.assert_problem(denied,429,"quota")
        self.assertEqual(denied[1]["Retry-After"],"2")
        self.now = 2
        self.assertEqual(self.write(tag=self.tag(),body=b'{"bio":"again"}')[0],204)

    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_node_independent_client(self):
        script = """
const r = await fetch(process.argv[1]);
const v = await r.json();
if (r.status !== 200 || v.username !== 'alice' ||
    Object.hasOwn(v, 'email')) process.exit(1);
const c = await fetch(process.argv[1], {headers:{
  'If-None-Match': r.headers.get('etag')
}});
if (c.status !== 304 || (await c.text()) !== '') process.exit(2);
"""
        # Node's fetch may send a coding preference; reuse its selected ETag.
        result = subprocess.run(["node", "--input-type=module", "-e", script,
                                 f"http://127.0.0.1:{self.port}{PUBLIC}"],
                                capture_output=True, timeout=5)
        self.assertEqual(result.returncode,0,result.stderr.decode())


    def browser(self, origin, method="OPTIONS", **more):
        self.api.web_origin = "https://app.example.test"
        return self.req(method, BIO, None, {"Origin": origin, **more})

    def test_preflight_for_the_allowed_origin(self):
        ask = {"Access-Control-Request-Method": "PUT"}
        status, fields, _ = self.browser("https://app.example.test", **ask)
        self.assertEqual(status, 204)
        self.assertEqual(fields["Access-Control-Allow-Origin"],
                         "https://app.example.test")
        self.assertIn("If-Match", fields["Access-Control-Allow-Headers"])
        self.assertIn("PUT", fields["Access-Control-Allow-Methods"])

    def test_other_origin_gets_no_permission(self):
        for origin in ("https://evil.example.test", "null"):
            fields = self.browser(origin, **{"Access-Control-Request-Method": "PUT"})[1]
            self.assertEqual(fields["Vary"], "Origin")
            self.assertFalse([n for n in fields if n.startswith("Access-Control")])

    def test_a_failure_is_shared_too(self):
        answer = self.browser("https://app.example.test", "GET")
        self.assert_problem(answer, 401, "unauthenticated")
        self.assertIn("ETag", answer[1]["Access-Control-Expose-Headers"])

    def test_no_sharing_by_default(self):
        fields = self.req("GET", PUBLIC, headers={"Origin": "https://app.example.test"})[1]
        self.assertNotIn("Access-Control-Allow-Origin", fields)

    def test_small_server(self):
        server, token = bio_server.serve(0)
        server.RequestHandlerClass.log_message = lambda *_: None
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]
        self.token = token
        tag = self.tag()
        self.assert_problem(self.write(), 428, "precondition-required")
        self.assertEqual(self.write(tag=tag)[0], 204)
        self.assert_problem(self.write(tag=tag), 412, "stale")
        self.assert_problem(self.req("PUT", BIO, None, {**self.auth(), "Content-Length": "2049"}), 413, "size")
        self.assert_problem(self.req("PUT", BIO, None, {**self.auth(), "Transfer-Encoding": "chunked"}), 411, "length")
        self.assert_problem(self.req("GET", BIO), 401, "unauthenticated")
        self.assert_problem(self.req("GET", PUBLIC), 404, "not-found")
        self.assert_problem(self.req("GET", BIO, headers={**self.auth(), "Accept": ";;"}), 400, "request")

    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_javascript_pages(self):
        script = """
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {allProfiles} from "./page_client.mjs";
const url = process.argv[1] + "/v1/users?limit=1", seen = [];
for await (const {id} of allProfiles(url)) seen.push(id);
assert.deepEqual(seen, ["user-a", "user-b", "user-c", "user-d"]);
await assert.rejects(async () => {
  for await (const _ of allProfiles(url, 2));
}, /too many/);
const elsewhere = createServer((_, response) => {
  response.writeHead(302, {Location: url}).end();
});
await new Promise(ready => elsewhere.listen(0, "127.0.0.1", ready));
await assert.rejects(
  allProfiles(`http://127.0.0.1:${elsewhere.address().port}/`).next(), TypeError);
elsewhere.closeAllConnections();
elsewhere.close();
globalThis.fetch = async () => Response.json({items: [], next: "https://evil.example.test/"});
await assert.rejects(allProfiles(url).next(), /another server/);
"""
        result = subprocess.run(["node", "--input-type=module", "-e", script, f"http://127.0.0.1:{self.port}"],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr.decode())

    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_javascript_editor(self):
        self.api.limiter = TokenBuckets(4, 0.5)
        script = """
import assert from "node:assert/strict";
import {readBio, saveBio} from "./bio_client.mjs";
const [url, token] = process.argv.slice(1);
const waits = [];
const wait = async ms => { waits.push(ms); };
const mine = await readBio(url, token);
const theirs = await readBio(url, token);
assert.deepEqual(await saveBio(url, token, "Engineer", theirs.tag),
                 {saved: true});
assert.deepEqual(await saveBio(url, token, "Writer", mine.tag),
                 {saved: false, reason: "changed"});
const now = await readBio(url, token);
assert.equal(now.bio, "Engineer");
assert.deepEqual(await saveBio(url, token, "x".repeat(161), now.tag),
  {saved: false, reason: "invalid",
   errors: [{target: "/bio", code: "invalid-biography"}]});
assert.deepEqual(await saveBio(url, token, "Writer", now.tag), {saved: true});
const last = await readBio(url, token);
await assert.rejects(saveBio(url, token, "Poet", last.tag, wait), /429/);
assert.deepEqual(waits, [2000, 2000]);
assert.equal((await readBio(url, token)).bio, "Writer");
assert.deepEqual(await saveBio(url, "expired", "Poet", last.tag),
                 {saved: false, reason: "sign-in"});
"""
        result = subprocess.run(["node", "--input-type=module", "-e", script,
                                 f"http://127.0.0.1:{self.port}{BIO}", self.token],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr.decode())


class ContractDescription(unittest.TestCase):
    def test_selected_openapi_artifact(self):
        from pathlib import Path
        from openapi_spec_validator import validate
        from jsonschema import Draft202012Validator
        spec = json.loads(Path(__file__).with_name(
            "api-biography.openapi.json").read_text())
        validate(spec)
        schemas = spec["components"]["schemas"]
        biography = Draft202012Validator(schemas["Biography"])
        self.assertTrue(biography.is_valid({"bio": None}))
        self.assertFalse(biography.is_valid({"bio": "x", "email": "x"}))
        self.assertFalse(biography.is_valid({"bio": "x" * 161}))
        self.assertFalse(Draft202012Validator(schemas["MergePatch"]).is_valid(
            {"bio": None}))
