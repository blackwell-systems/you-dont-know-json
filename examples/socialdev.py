"""Offline profile examples for the SocialDev running case."""

import json
import xml.etree.ElementTree as ET
import gzip

from duplicate_names import reject_duplicate_names

# tag::profile[]
PROFILE = {
    "id": "user-5f9d88c",
    "username": "alice",
    "created": "2023-01-15T10:30:00Z",
    "bio": "Software engineer",
    "followers": 1234,
    "following": 567,
    "verified": True,
    "skills": ["Go", "Rust", "Distributed Systems"],
}
# end::profile[]


# tag::representations[]
def encode_profile():
    json_bytes = json.dumps(
        PROFILE, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")

    user = ET.Element("user")
    for name, value in PROFILE.items():
        child = ET.SubElement(user, name)
        if name == "skills":
            for skill in value:
                ET.SubElement(child, "skill").text = skill
        elif name == "verified":
            child.text = str(value).lower()
        else:
            child.text = str(value)
    xml_bytes = ET.tostring(user, encoding="utf-8")
    return json_bytes, xml_bytes
# end::representations[]


# tag::bio-update[]
def reject_constant(token):
    raise ValueError(f"non-JSON token: {token}")


def decode_bio_update(text):
    patch = json.loads(
        text,
        object_pairs_hook=reject_duplicate_names,
        parse_constant=reject_constant,
    )
    if not isinstance(patch, dict) or set(patch) != {"bio"}:
        raise ValueError("expected exactly one field: bio")
    bio = patch["bio"]
    if bio is not None and not isinstance(bio, str):
        raise ValueError("bio must be a string or null")
    return bio
# end::bio-update[]


if __name__ == "__main__":
    for label, data in zip(("JSON", "XML"), encode_profile()):
        print(f"{label}: {len(data)} bytes")
        print(f"gzip: {len(gzip.compress(data, mtime=0))} bytes")
    for text in ('{"bio":"Hello"}', '{"bio":null}',
                 '{"verified":true}', '{}', '{"bio":3}'):
        try:
            print(f"{text}: {decode_bio_update(text)!r}")
        except ValueError as error:
            print(f"{text}: {error}")
