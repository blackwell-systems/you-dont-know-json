"""Cross-chapter integration specimen. No network or production services."""
import io

from jsonschema.exceptions import ValidationError

from jsonl_records import encode_record, records
from profile_adapter import public_profile_v1, public_profile_v2
from rpc_protocol import decode, encode
from schema_references import profile_validator
from schema_validation import BIO
from security_admission import admit_bio
from security_tokens import secured_dispatcher
from wire_formats import response_variant, unpack

JSON = "application/json"
MSGPACK = "application/vnd.msgpack"
PUBLIC = profile_validator()


# tag::publish-profile[]
def public_projection(record):
    value = public_profile_v1(record)
    PUBLIC.validate(value)
    return value


def profile_response(record, media_type):
    value = public_projection(record)
    return response_variant(value, media_type, "identity")
# end::publish-profile[]


# tag::read-variant[]
def receive_profile(headers, body, accepted):
    media_type = headers.get("Content-Type")
    if media_type not in accepted:
        raise ValueError("Representation not admitted")
    if headers.get("Content-Encoding", "identity") != "identity":
        raise ValueError("Content coding not admitted")
    if len(body) > 16_384:
        raise ValueError("Representation too large")
    if media_type == JSON:
        value = decode(body)
    elif media_type == MSGPACK:
        value = unpack(body)
    else:
        raise ValueError("No configured decoder")
    PUBLIC.validate(value)
    return value
# end::read-variant[]


# tag::apply-update[]
def update_request(verifier, service, token, body,
                   expected_revision, operation_key, request_id):
    principal = verifier.verify(token)
    bio = admit_bio(body)
    BIO.validate({"bio": bio})
    request = {
        "jsonrpc": "2.0", "id": request_id,
        "method": "profile.updateBio",
        "params": {"user_id": "user-a", "bio": bio,
                   "expected_revision": expected_revision,
                   "operation_key": operation_key},
    }
    dispatcher = secured_dispatcher(service, principal)
    return decode(dispatcher.handle(encode(request)))
# end::apply-update[]


# tag::export-profile[]
def export_profiles(internal_records):
    for record in internal_records:
        yield encode_record(public_projection(record))


def consume_export(source):
    for record in records(source, require_lf=True):
        if record.issue is not None:
            raise ValueError(record.issue)
        PUBLIC.validate(record.value)
        yield record.value
# end::export-profile[]


def observations():
    internal = {"id": "user-a", "username": "alice", "bio": None,
                "email": "alice@example.test", "revision": 2}
    account = {"id": "user-a", "handle": "alice",
               "email": "alice@example.test"}
    mapped = public_profile_v2(account, {"user-a": None})
    print("layout replacement:", mapped == public_projection(internal))
    for media in (JSON, MSGPACK):
        headers, body = profile_response(internal, media)
        for label, permitted in [("JSON only", {JSON}),
                                 ("dual format", {JSON, MSGPACK})]:
            try:
                value = receive_profile(headers, body, permitted)
                outcome = "same value" if value == mapped else "changed value"
            except (ValueError, ValidationError):
                outcome = "rejected"
            print(f"{media} -> {label}: {outcome} ({len(body)} bytes)")
    line = b"".join(export_profiles([internal]))
    print("export projection:", list(consume_export(io.BytesIO(line))))


if __name__ == "__main__":
    observations()
