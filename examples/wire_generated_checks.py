"""High-level CBOR library and generated Protobuf code.

This file needs wire_profile_pb2.py, which a Protobuf compiler generates from
wire_profile.proto, so the unittest suite does not include it. Install
requirements-wire.txt and requirements-wire-candidate.txt. Then use a compiler
release that suits the installed Protobuf package, for example:

    python -m pip install grpcio-tools==1.76.0
    python -m grpc_tools.protoc -I. --python_out=. wire_profile.proto
    python wire_generated_checks.py
"""
import io
import cbor2
from wire_formats import CBOR_PROFILE, PROTO_PROFILE, PROFILE
from wire_profile_pb2 import ProfileV1, ProfileV2, BiographyUpdate


# tag::cbor-library[]
def cbor_round_trip(value):
    data = cbor2.dumps(value)
    stream = io.BytesIO(data)
    # A decoder that reads ahead would hide trailing bytes.
    result = cbor2.CBORDecoder(stream).decode()
    if stream.read(1):
        raise ValueError("extra bytes after CBOR item")
    return result
# end::cbor-library[]


# tag::protobuf-library[]
def protobuf_round_trip(value):
    message = ProfileV1(**value)
    data = message.SerializeToString()
    received = ProfileV1.FromString(data)
    return received
# end::protobuf-library[]


def main():
    assert cbor_round_trip(PROFILE) == PROFILE
    assert cbor2.loads(CBOR_PROFILE) == PROFILE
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
    print("CBOR and Protobuf checks passed")


if __name__ == "__main__":
    main()
