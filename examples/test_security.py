import base64
import concurrent.futures
import json
import time
import unittest

import jwt
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric import rsa

from rpc_protocol import SocialDev
from security_admission import admit_bio, display_bio, new_database, store_bio
from security_refresh import RefreshFamily, RejectedRefresh
from security_representation import aad_roundtrip, sorted_python
from webhook_signature import receive, sign
from security_tokens import (AUDIENCE, ISSUER, TYPE, InvalidToken,
                             Verifier, claims_for, load_keys, mint, secured_dispatcher)
from jwt.algorithms import RSAAlgorithm
from pkce import challenge, new_verifier


class KeySetTests(unittest.TestCase):
    def test_pkce_rfc_7636_example(self):
        self.assertEqual(challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"),
                         "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM")
        self.assertEqual(len(new_verifier()), 43)

    def test_private_symmetric_and_repeated_keys(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public = {**RSAAlgorithm.to_jwk(key.public_key(), as_dict=True), "kid": "a"}
        private = {**RSAAlgorithm.to_jwk(key, as_dict=True), "kid": "a"}
        self.assertEqual(list(load_keys(json.dumps({"keys": [public]}))), ["a"])
        for keys in ([private], [public, public], [{"kty": "oct", "k": "AA", "kid": "a"}]):
            with self.subTest(keys=len(keys)), self.assertRaises(ValueError):
                load_keys(json.dumps({"keys": keys}))


class WebhookTests(unittest.TestCase):
    KEY = b"shared-secret-for-this-test"
    BODY = b'{"delivery": "d-1", "event": "profile"}'

    def test_original_bytes(self):
        tag = sign(self.KEY, 1000, self.BODY)
        self.assertEqual(
            receive(self.KEY, 1000, self.BODY, tag, now=1100)["delivery"],
            "d-1")

    def test_serialized_again(self):
        tag = sign(self.KEY, 1000, self.BODY)
        again = json.dumps(json.loads(self.BODY),
                           separators=(",", ":")).encode()
        with self.assertRaisesRegex(ValueError, "signature"):
            receive(self.KEY, 1000, again, tag, now=1100)

    def test_signature_that_is_not_ascii(self):
        with self.assertRaisesRegex(ValueError, "signature"):
            receive(self.KEY, 1000, self.BODY, "\u00e9", now=1100)

    def test_old_and_changed_timestamp(self):
        tag = sign(self.KEY, 1000, self.BODY)
        with self.assertRaisesRegex(ValueError, "timestamp"):
            receive(self.KEY, 1000, self.BODY, tag, now=1301)
        with self.assertRaisesRegex(ValueError, "signature"):
            receive(self.KEY, 1300, self.BODY, tag, now=1301)


class TokenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.other = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        self.verifier = Verifier({"current": self.key.public_key()})

    def sign(self, claims=None, headers=None, key=None):
        return jwt.encode(claims_for() if claims is None else claims,
                          key or self.key, algorithm="RS256",
                          headers=headers or {"kid": "current", "typ": TYPE})

    def rejected_claim(self, **changes):
        with self.assertRaisesRegex(InvalidToken, "^Token rejected$"):
            self.verifier.verify(self.sign(claims_for() | changes))

    def test_valid_principal(self):
        p = self.verifier.verify(mint(self.key, "current", "user-a",
                                      "profile:read profile:write"))
        self.assertEqual(p.issuer, ISSUER)
        self.assertEqual(p.subject, "user-a")
        self.assertEqual(p.scopes, {"profile:read", "profile:write"})

    def test_bad_signature(self):
        with self.assertRaises(InvalidToken):
            self.verifier.verify(self.sign(key=self.other))

    def test_tampered_original_bytes(self):
        header, _, sig = self.sign().split(".")
        changed = base64.urlsafe_b64encode(
            json.dumps(claims_for("user-b")).encode()).rstrip(b"=").decode()
        with self.assertRaises(InvalidToken):
            self.verifier.verify(".".join((header, changed, sig)))

    def test_other_algorithm(self):
        token = jwt.encode(claims_for(), b"a" * 32, algorithm="HS256",
                           headers={"kid": "current", "typ": TYPE})
        with self.assertRaises(InvalidToken):
            self.verifier.verify(token)

    def test_none_algorithm(self):
        token = jwt.encode(claims_for(), None, algorithm="none",
                           headers={"kid": "current", "typ": TYPE})
        with self.assertRaises(InvalidToken):
            self.verifier.verify(token)

    def test_unknown_kid(self):
        with self.assertRaises(InvalidToken):
            self.verifier.verify(self.sign(headers={"kid": "unknown",
                                                    "typ": TYPE}))

    def test_wrong_token_type(self):
        with self.assertRaises(InvalidToken):
            self.verifier.verify(self.sign(headers={"kid": "current",
                                                    "typ": "at+jwt"}))

    def test_extra_header(self):
        with self.assertRaises(InvalidToken):
            self.verifier.verify(self.sign(headers={"kid": "current",
                                                    "typ": TYPE,
                                                    "extra": "unapproved"}))

    def test_missing_claim(self):
        claims = claims_for()
        del claims["exp"]
        with self.assertRaises(InvalidToken):
            self.verifier.verify(self.sign(claims))

    def test_expired(self):
        with self.assertRaises(InvalidToken):
            self.verifier.verify(self.sign(claims_for(now=int(time.time())-330)))

    def test_future_nbf(self):
        self.rejected_claim(nbf=int(time.time()) + 60)

    def test_future_iat(self):
        with self.assertRaises(InvalidToken):
            self.verifier.verify(self.sign(claims_for(now=int(time.time())+60)))

    def test_wrong_issuer(self):
        self.rejected_claim(iss="https://other.example.test")

    def test_wrong_audience(self):
        self.rejected_claim(aud="other-service")

    def test_array_audience(self):
        self.rejected_claim(aud=[AUDIENCE])

    def test_claim_type(self):
        self.rejected_claim(exp=True)
        self.rejected_claim(iat="123")
        self.rejected_claim(nbf=1.0)

    def test_overlong_lifetime(self):
        self.rejected_claim(exp=int(time.time()) + 3600)

    def test_scope_policy(self):
        for scope in ("", "profile:admin", "profile:read profile:read"):
            self.rejected_claim(scope=scope)

    def test_unexpected_claim(self):
        self.rejected_claim(actor="user-b")

    def test_invalid_subject(self):
        self.rejected_claim(sub="")
        self.rejected_claim(sub=["user-a"])

    def test_compact_encoding(self):
        for invalid in ("a.b", "a.b.c.d.e", "é", "x" * 8193,
                        "dGVzdA=.a.b", "a.b.c", "a..b"):
            with self.subTest(invalid=invalid[:20]):
                with self.assertRaises(InvalidToken):
                    self.verifier.verify(invalid)

    def test_signed_duplicate_claim(self):
        body = json.dumps(claims_for()).encode()
        body = body[:-1] + b',"sub":"user-b"}'
        token = jwt.api_jws.encode(body, self.key, algorithm="RS256",
                                   headers={"kid": "current", "typ": TYPE})
        with self.assertRaises(InvalidToken):
            self.verifier.verify(token)

    def test_revoked(self):
        token = self.sign()
        principal = self.verifier.verify(token)
        with self.assertRaises(InvalidToken):
            self.verifier.verify(token, revoked={principal.token_id})

    def test_key_overlap_and_removal(self):
        old = self.sign()
        new = mint(self.other, "next", "user-a", "profile:read")
        overlap = Verifier({"current": self.key.public_key(),
                            "next": self.other.public_key()})
        for token in (old, new):
            self.assertEqual(overlap.verify(token).subject, "user-a")
        retired = Verifier({"next": self.other.public_key()})
        self.assertEqual(retired.verify(new).subject, "user-a")
        with self.assertRaises(InvalidToken):
            retired.verify(old)

    def test_key_config(self):
        with self.assertRaises(ValueError):
            Verifier({"current": self.key})
        with self.assertRaises(ValueError):
            Verifier({"current": b"not-a-key"})

    def invoke_update(self, principal, **extra):
        request = {"jsonrpc": "2.0", "id": 1,
                   "method": "profile.updateBio",
                   "params": {"user_id": "user-a", "bio": "New",
                              "expected_revision": 0, "operation_key": "op1"}
                              | extra}
        service = SocialDev()
        result = secured_dispatcher(service, principal).dispatch(request)
        return result, service

    def test_authorized_update(self):
        p = self.verifier.verify(self.sign(claims_for(scope="profile:write")))
        result, service = self.invoke_update(p)
        self.assertEqual(result["result"]["revision"], 1)
        self.assertEqual(service.bio, "New")

    def test_read_only(self):
        p = self.verifier.verify(self.sign())
        result, service = self.invoke_update(p)
        self.assertEqual(result["error"]["code"], 2001)
        self.assertIsNone(service.bio)

    def test_other_subject(self):
        p = self.verifier.verify(self.sign(claims_for("user-b", "profile:write")))
        result, service = self.invoke_update(p)
        self.assertEqual(result["error"]["code"], 2001)
        self.assertIsNone(service.bio)

    def test_no_caller_actor(self):
        p = self.verifier.verify(self.sign(claims_for(scope="profile:write")))
        result, service = self.invoke_update(p, actor="user-a")
        self.assertEqual(result["error"]["code"], -32602)
        self.assertIsNone(service.bio)

    def test_exact_signed_bytes(self):
        first = b'{"a":1,"b":2}'
        second = b'{ "b":2, "a":1 }'
        self.assertEqual(json.loads(first), json.loads(second))
        tokens = [jwt.api_jws.encode(data, self.key, algorithm="RS256")
                  for data in (first, second)]
        self.assertNotEqual(tokens[0], tokens[1])
        for data, token in zip((first, second), tokens):
            actual = jwt.api_jws.decode_complete(
                token, self.key.public_key(), algorithms=["RS256"])
            self.assertEqual(actual["payload"], data)


class AdmissionTests(unittest.TestCase):
    def test_nullable(self):
        self.assertIsNone(admit_bio(b'{"bio":null}'))

    def test_reject_wrong_shape(self):
        for body in (b'[]', b'{}', b'{"bio":3}', b'{"bio":NaN}',
                     b'{"bio":"a","bio":"b"}', b'{"bio":"a","actor":"b"}',
                     b'{"bio":"\\ud800"}', b'{"bio":"\xff"}'):
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    admit_bio(body)

    def test_limits(self):
        for body in (json.dumps({"bio": "a"*161}).encode(), b" "*2049):
            with self.assertRaises(ValueError):
                admit_bio(body)

    def test_destination(self):
        db = new_database()
        try:
            bio = admit_bio(json.dumps({"bio": "O'Neil <literal>"}).encode())
            store_bio(db, "user-a", bio)
            self.assertEqual(db.execute("SELECT bio FROM profiles ORDER BY id")
                             .fetchall(), [(bio,), (None,)])
            self.assertEqual(display_bio(bio), "<p>O&#x27;Neil &lt;literal&gt;</p>")
        finally:
            db.close()


class RefreshTests(unittest.TestCase):
    def test_rotation(self):
        f = RefreshFamily("a", 100)
        self.assertEqual(f.rotate("a", "b", 10), "b")
        self.assertEqual(f.rotate("b", "c", 20), "c")

    def test_reuse_revokes_successor(self):
        f = RefreshFamily("a", 100)
        f.rotate("a", "b", 10)
        with self.assertRaises(RejectedRefresh):
            f.rotate("a", "c", 20)
        with self.assertRaises(RejectedRefresh):
            f.rotate("b", "d", 30)

    def test_unknown_keeps_family(self):
        f = RefreshFamily("a", 100)
        with self.assertRaises(RejectedRefresh):
            f.rotate("unknown", "b", 10)
        self.assertEqual(f.rotate("a", "b", 11), "b")

    def test_expired(self):
        with self.assertRaises(RejectedRefresh):
            RefreshFamily("a", 100).rotate("a", "b", 100)

    def test_concurrent_reuse(self):
        f = RefreshFamily("a", 100)
        def attempt(next_id):
            try:
                f.rotate("a", next_id, 10)
                return True
            except RejectedRefresh:
                return False
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(attempt, ("b", "c"))), [False, True])
        self.assertTrue(f.revoked)
        self.assertIsNone(f.active)


class RepresentationTests(unittest.TestCase):
    def test_aead(self):
        cipher, nonce, aad, encoded = aad_roundtrip()
        self.assertEqual(cipher.decrypt(nonce, encoded, aad), b'{"bio":"Hello"}')

    def test_aead_context_changed(self):
        cipher, nonce, aad, encoded = aad_roundtrip()
        with self.assertRaises(InvalidTag):
            cipher.decrypt(nonce, encoded, aad + b"changed")

    def test_aead_tag_changed(self):
        cipher, nonce, aad, encoded = aad_roundtrip()
        with self.assertRaises(InvalidTag):
            cipher.decrypt(nonce, encoded[:-1] + bytes([encoded[-1]^1]), aad)

    def test_numeric_serialization(self):
        self.assertEqual(sorted_python(), '{"numbers":[1.0,-0.0,1e-07]}')

    def test_unicode_sorting(self):
        self.assertEqual(sorted(["\uE000", "\U0001F600"]),
                         ["\uE000", "\U0001F600"])
