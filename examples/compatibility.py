"""Exercise two writer versions against three reader contracts."""
import json

V1 = '{"id":"user-5f9d88c","username":"alice"}'
V2 = '{"id":"user-5f9d88c","username":"alice","bio":"Hello"}'


# tag::reader-v1[]
def read_v1(profile, *, closed):
    required = {"id", "username"}
    if not isinstance(profile, dict) or not required <= profile.keys():
        raise ValueError("missing profile fields")
    if closed and profile.keys() != required:
        raise ValueError("unexpected profile fields")
    if any(not isinstance(profile[key], str) for key in required):
        raise ValueError("profile fields must be strings")
    return {key: profile[key] for key in ("id", "username")}
# end::reader-v1[]


# tag::reader-v2[]
def read_v2(fields):
    profile = read_v1(fields, closed=False)
    if "bio" in fields:
        bio = fields["bio"]
        if bio is not None and not isinstance(bio, str):
            raise ValueError("bio must be a string or null")
        profile["bio"] = bio
    return profile
# end::reader-v2[]


def outcomes():
    for name, reader in (
        ("v1 closed", lambda text: read_v1(text, closed=True)),
        ("v1 open", lambda text: read_v1(text, closed=False)),
        ("v2", read_v2),
    ):
        results = []
        for text in (V1, V2):
            try:
                reader(json.loads(text))
                results.append("accept")
            except ValueError:
                results.append("reject")
        yield name, *results


if __name__ == "__main__":
    for name, v1, v2 in outcomes():
        print(f"{name}: {v1}, {v2}")
