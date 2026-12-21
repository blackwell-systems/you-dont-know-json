"""Two internal layouts mapped to one deliberately small public contract."""
import json

ID = "user-5f9d88c"
V1 = {
    "id": ID, "username": "alice", "bio": "Hello",
    "email": "alice@example.com", "verified": False,
}
V2_ACCOUNT = {
    "id": ID, "handle": "alice",
    "email": "alice@example.com", "verified": False,
}
V2_BIOS = {ID: "Hello"}


# tag::public-v1[]
def public_profile_v1(record):
    return {
        "id": record["id"],
        "username": record["username"],
        "bio": record["bio"],
    }
# end::public-v1[]


# tag::public-v2[]
def public_profile_v2(account, biographies):
    return {
        "id": account["id"],
        "username": account["handle"],
        "bio": biographies[account["id"]],
    }
# end::public-v2[]


def public_json(profile):
    return json.dumps(profile, separators=(",", ":"), sort_keys=True)


if __name__ == "__main__":
    one = public_profile_v1(V1)
    two = public_profile_v2(V2_ACCOUNT, V2_BIOS)
    print("v1:", public_json(one))
    print("v2:", public_json(two))
    print("same public value:", one == two)
