import gzip
import io
import unittest

from cryptography.hazmat.primitives.asymmetric import rsa
from jsonschema.exceptions import ValidationError

from architecture_audit import (
    JSON, MSGPACK, PUBLIC, consume_export, export_profiles,
    profile_response, public_projection, receive_profile, update_request,
)
from profile_adapter import public_profile_v2
from rpc_protocol import SocialDev
from security_tokens import InvalidToken, Verifier, mint
from wire_formats import pack


class IntegrationAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537,
                                           key_size=2048)

    def setUp(self):
        self.record = {"id": "user-a", "username": "alice", "bio": None,
                       "email": "alice@example.test", "revision": 0}
        self.value = {"id": "user-a", "username": "alice", "bio": None}
        self.service = SocialDev()
        self.verifier = Verifier({"k": self.key.public_key()})

    def token(self, subject="user-a", scope="profile:write"):
        return mint(self.key, "k", subject, scope)

    def test_projection_removes_private_and_internal_fields(self):
        self.assertEqual(public_projection(self.record), self.value)

    # tag::whole[]
    def test_direct_storage_shape_invalid(self):
        with self.assertRaises(ValidationError):
            PUBLIC.validate(self.record)
    # end::whole[]

    def test_alternative_layout_public_value(self):
        other = {"id": "user-a", "handle": "alice", "email": "private"}
        self.assertEqual(public_profile_v2(other, {"user-a": None}),
                         public_projection(self.record))

    def test_selected_values_across_layout_wire_and_export(self):
        for bio in (None, "", "café 🌱", "first\nsecond"):
            with self.subTest(bio=bio):
                self.record["bio"] = bio
                expected = self.value | {"bio": bio}
                other = {"id": "user-a", "handle": "alice"}
                self.assertEqual(public_profile_v2(other, {"user-a": bio}),
                                 expected)
                for media in (JSON, MSGPACK):
                    h, b = profile_response(self.record, media)
                    self.assertEqual(receive_profile(h, b, {media}), expected)
                content = b"".join(export_profiles([self.record]))
                self.assertEqual(list(consume_export(io.BytesIO(content))),
                                 [expected])

    def test_absence_cannot_be_converted_to_null_silently(self):
        del self.record["bio"]
        with self.assertRaises(KeyError):
            public_projection(self.record)

    def test_invalid_projection(self):
        self.record["id"] = "wrong"
        with self.assertRaises(ValidationError):
            profile_response(self.record, JSON)

    def test_json_reader_original(self):
        h, b = profile_response(self.record, JSON)
        self.assertEqual(receive_profile(h, b, {JSON}), self.value)

    def test_msgpack_rejected_by_old_receiver(self):
        h, b = profile_response(self.record, MSGPACK)
        with self.assertRaisesRegex(ValueError, "Representation not admitted"):
            receive_profile(h, b, {JSON})

    def test_dual_format_semantic_equality(self):
        one = profile_response(self.record, JSON)
        two = profile_response(self.record, MSGPACK)
        self.assertNotEqual(one[1], two[1])
        for h, b in (one, two):
            self.assertEqual(receive_profile(h, b, {JSON, MSGPACK}),
                             self.value)

    def test_media_type_mismatch(self):
        _, b = profile_response(self.record, MSGPACK)
        with self.assertRaises(ValueError):
            receive_profile({"Content-Type": JSON}, b, {JSON})

    def test_content_coding_independent_gate(self):
        h, b = profile_response(self.record, JSON)
        h["Content-Encoding"] = "gzip"
        with self.assertRaisesRegex(ValueError, "Content coding"):
            receive_profile(h, gzip.compress(b), {JSON})

    def test_unsupported_type_even_if_listed(self):
        with self.assertRaisesRegex(ValueError, "No configured decoder"):
            receive_profile({"Content-Type": "other"}, b"{}", {"other"})

    def test_duplicate_json_payload(self):
        b = b'{"id":"user-a","id":"user-b","username":"a","bio":null}'
        with self.assertRaises(ValueError):
            receive_profile({"Content-Type": JSON}, b, {JSON})

    def test_valid_binary_wrong_shape(self):
        with self.assertRaises(ValidationError):
            receive_profile({"Content-Type": MSGPACK}, pack(self.record),
                            {MSGPACK})

    def test_representation_size(self):
        with self.assertRaisesRegex(ValueError, "too large"):
            receive_profile({"Content-Type": JSON}, b" " * 16385, {JSON})

    def test_export_uses_same_contract(self):
        content = b"".join(export_profiles([self.record]))
        self.assertEqual(list(consume_export(io.BytesIO(content))),
                         [self.value])

    def test_export_ending(self):
        content = b"".join(export_profiles([self.record]))
        with self.assertRaisesRegex(ValueError, "unterminated"):
            list(consume_export(io.BytesIO(content[:-1])))

    def test_export_prefix_is_not_complete_dataset(self):
        content = b"".join(export_profiles([self.record]))
        source = io.BytesIO(content + b"{}\n")
        values = consume_export(source)
        self.assertEqual(next(values), self.value)
        with self.assertRaises(ValidationError):
            next(values)

    def request(self, token, body=b'{"bio":"Hello"}',
                revision=0, op="op", request_id=1):
        return update_request(self.verifier, self.service, token, body,
                              revision, op, request_id)

    def test_authorized_update_and_public_view(self):
        reply = self.request(self.token())
        self.assertEqual(reply["result"]["revision"], 1)
        actual = self.service.get("user-a")
        self.assertEqual(public_projection(actual),
                         self.value | {"bio": "Hello"})

    def test_bad_credential_before_write(self):
        with self.assertRaises(InvalidToken):
            self.request("invalid")
        self.assertEqual(self.service.revision, 0)

    # tag::unauthorized[]
    def test_authentic_but_unauthorized(self):
        for token in (self.token(scope="profile:read"),
                      self.token(subject="user-b")):
            self.assertEqual(self.request(token)["error"]["code"], 2001)
        self.assertEqual(self.service.revision, 0)
    # end::unauthorized[]

    def test_valid_json_disallowed_write_shape(self):
        with self.assertRaises(ValueError):
            self.request(self.token(), b'{"bio":"Hi","verified":true}')
        self.assertEqual(self.service.revision, 0)

    def test_idempotency_with_new_request_id(self):
        token = self.token()
        first = self.request(token)
        again = self.request(token, request_id=2)
        self.assertEqual(first["result"], again["result"])
        self.assertNotEqual(first["id"], again["id"])
        self.assertEqual(self.service.revision, 1)

    def test_operation_key_conflict(self):
        token = self.token()
        self.request(token)
        reply = self.request(token, b'{"bio":"Different"}')
        self.assertEqual(reply["error"]["code"], 2003)
        self.assertEqual(self.service.bio, "Hello")

    def test_revision_conflict_independent_of_authentication(self):
        token = self.token()
        self.request(token)
        reply = self.request(token, op="next")
        self.assertEqual(reply["error"]["code"], 2002)
        self.assertEqual(self.service.revision, 1)
