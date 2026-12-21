r"""High-level CBOR library and generated Protobuf code.

This file needs wire_profile_pb2.py, which a Protobuf compiler generates from
wire_profile.proto, so the unittest suite does not include it. Install
requirements-wire.txt and requirements-wire-candidate.txt. Then use a compiler
release that suits the installed Protobuf package, for example:

    python -m pip install grpcio-tools==1.76.0
    python -m grpc_tools.protoc -I. --python_out=. \
        wire_profile.proto wire_evolution.proto
    python wire_generated_checks.py
"""
import cbor2
from wire_formats import CBOR_PROFILE, PROTO_PROFILE, PROFILE, json_profile
# tag::imports[]
from wire_profile_pb2 import BiographyUpdate, ProfileV1, ProfileV2
from wire_evolution_pb2 import (ProfileList, ProfileReused,
                                ProfileV3)
# end::imports[]


# tag::cbor-library[]
def read_cbor(data):
    if len(data) > 65536:
        raise ValueError("message too large")
    try:
        value = cbor2.loads(data)
        shared = json_profile(value)
    except (cbor2.CBORDecodeError, RecursionError):
        raise ValueError("not a CBOR item") from None
    if not shared:
        raise ValueError("value outside shared profile")
    if cbor2.dumps(value, canonical=True) != data:
        raise ValueError("not in deterministic form")
    return value
# end::cbor-library[]


# tag::protobuf-library[]
def protobuf_round_trip(value):
    message = ProfileV1(**value)
    data = message.SerializeToString()
    received = ProfileV1.FromString(data)
    return received
# end::protobuf-library[]


def main():
    assert read_cbor(CBOR_PROFILE) == PROFILE
    # tag::cbor-refusals[]
    for name, text in {"repeated key": "a2 61 62 01 61 62 02",
                       "trailing byte": "07 08",
                       "long form of 7": "18 07",
                       "unknown tag": "d9 03 e7 01",
                       "cut short": "61"}.items():
        try:
            read_cbor(bytes.fromhex(text))
        except ValueError as error:
            print(f"{name}: {error}")
    # end::cbor-refusals[]
    # tag::cbor-order[]
    value = {"aa": 1, "b": 2}
    print(cbor2.dumps(value).hex(" "))
    print(cbor2.dumps(value, canonical=True).hex(" "))
    # end::cbor-order[]
    # tag::cbor-tags[]
    print(cbor2.loads(bytes.fromhex("c1 01")))
    print(cbor2.loads(bytes.fromhex("d9 03 e7 01")))
    # end::cbor-tags[]
    assert cbor2.loads(b"\x18\x07") == 7
    assert cbor2.loads(b"\x9f\x01\x02\xff") == [1, 2]
    fixture = ProfileV1.FromString(PROTO_PROFILE)
    assert fixture.id == PROFILE["id"]
    assert fixture.username == PROFILE["username"]
    assert fixture.verified is True
    assert protobuf_round_trip(PROFILE) == fixture

    # tag::protobuf-evolution[]
    new = ProfileV2(**PROFILE, display_name="")
    assert new.HasField("display_name")
    old = ProfileV1.FromString(new.SerializeToString())
    forwarded = ProfileV2.FromString(old.SerializeToString())
    assert forwarded.HasField("display_name")
    assert forwarded.display_name == ""
    # end::protobuf-evolution[]
    assert not ProfileV2(**PROFILE).HasField("display_name")

    # tag::protobuf-change[]
    empty = BiographyUpdate(bio="")
    clear = BiographyUpdate()
    clear.clear_bio.SetInParent()
    missing = BiographyUpdate()
    assert empty.WhichOneof("change") == "bio"
    assert clear.WhichOneof("change") == "clear_bio"
    assert missing.WhichOneof("change") is None
    # end::protobuf-change[]
    assert empty.SerializeToString() == b"\x0a\x00"
    assert clear.SerializeToString() == b"\x12\x00"

    # tag::protobuf-list[]
    batch = ProfileList(profiles=[
        ProfileV3(id="user-a", username="alice", skills=["Go"]),
        ProfileV3(id="user-b", username="bob"),
    ])
    received = ProfileList.FromString(batch.SerializeToString())
    for profile in received.profiles:
        print(profile.username, list(profile.skills))
    # end::protobuf-list[]

    # tag::protobuf-reuse[]
    stored = ProfileV2(id="user-a", display_name="Alice A.")
    data = stored.SerializeToString()
    print("country:", ProfileReused.FromString(data).country)
    known = ProfileV3.FromString(data).ListFields()
    print("version 3:", [field.name for field, _ in known])
    # end::protobuf-reuse[]
    print("CBOR and Protobuf checks passed")


if __name__ == "__main__":
    main()
