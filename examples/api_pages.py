"""Live keyset paging and an integrity-protected local continuation profile."""
import base64
import hmac
import re
from urllib.parse import urlencode

from rpc_protocol import decode
from wire_formats import json_bytes


class CursorError(Exception):
    pass


def encode64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def decode64(text):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", text):
        raise CursorError("invalid cursor")
    raw = base64.b64decode(text + "=" * (-len(text) % 4),
                          altchars=b"-_", validate=True)
    if encode64(raw) != text:
        raise CursorError("invalid cursor")
    return raw


# tag::cursor-token[]
def issue_cursor(key, prefix, limit, after):
    body = json_bytes({"v": 1, "prefix": prefix,
                       "limit": limit, "after": list(after)})
    mac = hmac.digest(key, body, "sha256")
    return encode64(body) + "." + encode64(mac)


def read_cursor(key, token, prefix, limit):
    if len(token) > 512:
        raise CursorError("invalid cursor")
    try:
        body, mac = map(decode64, token.split("."))
        expected = hmac.digest(key, body, "sha256")
        if not hmac.compare_digest(expected, mac):
            raise CursorError("invalid cursor")
        value = decode(body)
        if set(value) != {"v", "prefix", "limit", "after"}:
            raise CursorError("invalid cursor")
        if (value["v"] != 1 or value["prefix"] != prefix
                or value["limit"] != limit):
            raise CursorError("cursor does not match query")
        after = value["after"]
        if (type(after) is not list or len(after) != 2
                or type(after[0]) is not int
                or type(after[1]) is not str):
            raise CursorError("invalid cursor")
        return tuple(after)
    except (ValueError, TypeError, KeyError, RecursionError):
        raise CursorError("invalid cursor") from None
# end::cursor-token[]


def sort_key(record):
    return record["order"], record["id"]


def ordered(records, prefix):
    return sorted((r for r in records if r["username"].startswith(prefix)),
                  key=sort_key)


# tag::keyset-page[]
def keyset(records, prefix, limit, after=None):
    candidates = ordered(records, prefix)
    if after is not None:
        candidates = [r for r in candidates if sort_key(r) > after]
    probe = candidates[:limit + 1]
    items = probe[:limit]
    next_key = sort_key(items[-1]) if len(probe) > limit else None
    return items, next_key
# end::keyset-page[]


def offset_page(records, limit, offset):
    return ordered(records, "")[offset:offset + limit]


# tag::next-link[]
def next_link(key, prefix, limit, after):
    if after is None:
        return None
    token = issue_cursor(key, prefix, limit, after)
    return "/v1/users?" + urlencode(
        {"prefix": prefix, "limit": limit, "cursor": token})
# end::next-link[]
