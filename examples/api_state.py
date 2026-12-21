"""Local resource transitions; no database or external effects."""
from copy import deepcopy
from hashlib import sha256
from threading import Lock
from math import ceil

from profile_adapter import public_profile_v1
from schema_references import profile_validator
from schema_validation import BIO
from security_admission import admit_bio
from rpc_protocol import decode
from wire_formats import json_bytes

PUBLIC = profile_validator()


# tag::tags[]
def entity_tag(media, coding, body, revision=None, resource=""):
    parts = [media.encode(), coding.encode(), body,
             str(revision).encode(), resource.encode()]
    digest = sha256()
    for part in parts:
        digest.update(len(part).to_bytes(8, "big"))
        digest.update(part)
    return '"' + digest.hexdigest() + '"'


def bio_tag(account):
    return entity_tag("application/json", "identity",
                      json_bytes({"bio": account["bio"]}),
                      account["revision"], account["id"])
# end::tags[]


# tag::fault[]
class ApiFault(Exception):
    def __init__(self, status, code, detail, headers=None, errors=None):
        self.status = status
        self.code = code
        self.detail = detail
        self.headers = headers or {}
        self.errors = errors
# end::fault[]


# tag::validate-bio[]
def invalid_update(target="/bio"):
    return ApiFault(422, "invalid-update", "Invalid biography update.",
                    errors=[{"target": target,
                             "code": "invalid-biography"}])


def validate_bio_value(candidate):
    if type(candidate) is not dict or set(candidate) != {"bio"}:
        raise invalid_update("")
    try:
        bio = admit_bio(json_bytes(candidate))
        BIO.validate({"bio": bio})
        return bio
    except (ValueError, TypeError, RecursionError):
        raise invalid_update() from None
# end::validate-bio[]


# tag::patch-bio[]
def patch_bio(original, patch):
    candidate = deepcopy(original)
    if type(patch) is not list or not 1 <= len(patch) <= 8:
        raise invalid_update("")
    for operation in patch:
        if (type(operation) is not dict
                or set(operation) != {"op", "path", "value"}
                or operation["path"] != "/bio"):
            raise invalid_update("")
        value = validate_bio_value({"bio": operation["value"]})
        if operation["op"] == "test":
            if candidate["bio"] != value:
                raise ApiFault(409, "patch-test", "Patch test failed.")
        elif operation["op"] == "replace":
            candidate["bio"] = value
        else:
            raise invalid_update("")
    return candidate
# end::patch-bio[]


# tag::merge-bio[]
def merge_bio(original, patch):
    if type(patch) is not dict or set(patch) - {"bio"}:
        raise invalid_update("")
    candidate = deepcopy(original)
    for key, value in patch.items():
        if value is None:
            candidate.pop(key, None)
        else:
            candidate[key] = value
    # Removing required /bio fails; null is not assignment here.
    validate_bio_value(candidate)
    return candidate
# end::merge-bio[]


# tag::apply-update[]
def apply_update(original, media, raw):
    try:
        patch = decode(raw)
    except (ValueError, RecursionError):
        raise ApiFault(400, "malformed-json",
                       "Invalid JSON text.") from None
    if media == "application/json":
        candidate = patch
    elif media == "application/json-patch+json":
        candidate = patch_bio(original, patch)
    else:
        candidate = merge_bio(original, patch)
    return validate_bio_value(candidate)
# end::apply-update[]


class Accounts:
    def __init__(self):
        self.lock = Lock()
        self.rows = {
            f"user-{letter}": {"id": f"user-{letter}", "username": name,
                               "bio": None, "revision": 0, "order": order,
                               "email": f"{name}@example.test"}
            for letter, name, order in [("a", "alice", 10), ("b", "bob", 20),
                                         ("c", "carol", 20), ("d", "dan", 30)]
        }

    def row(self, user):
        with self.lock:
            if user not in self.rows:
                raise ApiFault(404, "not-found", "Resource not found.")
            return deepcopy(self.rows[user])

    def records(self):
        with self.lock:
            return deepcopy(list(self.rows.values()))

    # tag::conditional-update[]
    def update(self, user, expected, media, raw):
        with self.lock:
            account = self.rows.get(user)
            if account is None:
                raise ApiFault(404, "not-found", "Resource not found.")
            if expected != bio_tag(account):
                raise ApiFault(412, "stale",
                               "Read the current biography.")
            bio = apply_update({"bio": account["bio"]}, media, raw)
            if bio != account["bio"]:
                account["bio"] = bio
                account["revision"] += 1
    # end::conditional-update[]


def projected(account):
    value = public_profile_v1(account)
    PUBLIC.validate(value)
    return value


class TokenBuckets:
    """Fixed-cost, process-local token buckets; explicit monotonic clock."""
    def __init__(self, capacity, refill_per_second):
        if capacity <= 0 or refill_per_second <= 0:
            raise ValueError("positive capacity and refill required")
        self.capacity = capacity
        self.rate = refill_per_second
        self.lock = Lock()
        self.buckets = {}

    # tag::bucket[]
    def admit(self, partition, now):
        with self.lock:
            tokens, last = self.buckets.get(
                partition, (self.capacity, now))
            now = max(now, last)
            tokens = min(self.capacity,
                         tokens + (now - last) * self.rate)
            if tokens < 1:
                self.buckets[partition] = (tokens, now)
                return ceil((1 - tokens) / self.rate)
            self.buckets[partition] = (tokens - 1, now)
            return 0
    # end::bucket[]
