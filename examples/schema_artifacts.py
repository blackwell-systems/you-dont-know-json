"""Illustrate the difference between annotation and executable validation."""
from dataclasses import dataclass
import json
from pathlib import Path

from schema_validation import load_validator

ROOT = Path(__file__).parent


# tag::typed-record[]
@dataclass
class BioUpdate:
    bio: str | None


candidate = BioUpdate(bio=3)
# end::typed-record[]


# This deliberately violates a static annotation. Do not emulate it in code
# that has already established a valid application value.
def openapi_bio_validator():
    api = json.loads((ROOT / "socialdev.openapi.json").read_text())
    operation = api["paths"]["/users/{id}/bio"]["put"]
    body = operation["requestBody"]["content"]["application/json"]
    if body["schema"]["$ref"] != "./bio-update.schema.json":
        raise ValueError("unexpected schema reference")
    return load_validator("bio-update.schema.json")


if __name__ == "__main__":
    print("dataclass field:", candidate.bio)
    print("schema accepts:", openapi_bio_validator().is_valid({
        "bio": candidate.bio
    }))
