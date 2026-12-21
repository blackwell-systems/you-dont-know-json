"""Staged export using the actual Chapter 11 loopback public profile API."""
from http.client import HTTPConnection
import re
from urllib.parse import urlsplit

from api_state import PUBLIC
from jsonl_records import decode_payload, publish_export


def require_page(path):
    # Only a server-relative continuation on one known collection route.
    if (type(path) is not str or len(path) > 2048
            or any(ord(c) < 33 or ord(c) >= 127 for c in path)):
        raise ValueError("invalid continuation")
    url = urlsplit(path)
    if (url.scheme
            or url.netloc or url.path != "/v1/users" or url.fragment
            or "\\" in path):
        raise ValueError("invalid continuation")


# tag::fetch[]
def fetch_page(port, path, max_body=8192):
    require_page(path)
    conn = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request("GET", path, headers={
            "Accept": "application/json",
            "Accept-Encoding": "identity"})
        response = conn.getresponse()
        media = response.getheader("Content-Type")
        coding = response.getheader("Content-Encoding", "identity")
        if (response.status, media, coding) != (
                200, "application/json", "identity"):
            raise ValueError("unexpected page response")
        length = response.getheader("Content-Length")
        if not re.fullmatch("[0-9]{1,9}", length or ""):
            raise ValueError("invalid response length")
        if int(length) > max_body:
            raise ValueError("page too large")
        data = response.read(max_body + 1)
        if len(data) != int(length):
            raise ValueError("incomplete page")
        return decode_payload(data)
    finally:
        conn.close()
# end::fetch[]


# tag::pages[]
def pages(port, path="/v1/users?limit=2", *, max_pages=8,
          fetch=fetch_page):
    if not 1 <= max_pages <= 1024:
        raise ValueError("invalid page budget")
    seen = set()
    for _ in range(max_pages):
        require_page(path)
        if path in seen:
            raise ValueError("continuation cycle")
        seen.add(path)
        page = fetch(port, path)
        if (type(page) is not dict or set(page) != {"items", "next"}
                or type(page["items"]) is not list):
            raise ValueError("invalid page")
        for row in page["items"]:
            if (type(row) is not dict
                    or set(row) != {"id", "username", "bio"}
                    or type(row["id"]) is not str
                    or type(row["username"]) is not str
                    or type(row["bio"]) not in (str, type(None))):
                raise ValueError("invalid profile projection")
            if not PUBLIC.is_valid(row):
                raise ValueError("invalid profile schema")
            yield row
        path = page["next"]
        if path is None:
            return
        if type(path) is not str:
            raise ValueError("invalid continuation")
    raise ValueError("page budget exhausted")
# end::pages[]


def export_profiles(port, destination, **kwargs):
    # No destination replacement until the complete traversal succeeds.
    publish_export(destination, pages(port, **kwargs))
