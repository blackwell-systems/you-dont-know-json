"""Print the HTTP conversations of chapter 11, held with the real server.

Long tags, cursors and tokens are shortened. Server and Date are left out.
"""
import json
import re
import sys
from http.client import HTTPConnection

from cryptography.hazmat.primitives.asymmetric import rsa

from api_server import API, loopback
from security_tokens import Verifier, mint

BIO = "/v1/users/user-a/bio"
WEB = "https://app.example.test"


def shorten(text):
    text = re.sub(r'"([0-9a-f]{6})[0-9a-f]{58}"', r'"\1..."', text)
    text = re.sub(r"(cursor=.{8})[\w.-]+", r"\1...", text)
    return re.sub(r"Bearer .+", "Bearer ...", text)


def exchange(port, method, target, headers=(), body=None):
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request(method, target, body, dict(headers))
    reply = connection.getresponse()
    print(f"{method} {shorten(target)}")
    for name, value in dict(headers).items():
        print(shorten(f"{name}: {value}"))
    print(f"\n{body}\n" if body else "")
    print(reply.status, reply.reason)
    fields = dict(reply.getheaders())
    for name, value in fields.items():
        if name not in ("Server", "Date", "Content-Length"):
            print(shorten(f"{name}: {value}"))
    content = reply.read()
    connection.close()
    if content:
        print("\n" + shorten(json.dumps(json.loads(content), indent=2)))
    print("---")
    return fields, content


def main(part):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    api = API(Verifier({"demo": key.public_key()}))
    api.cursor_key = b"k" * 32  # Only so that the output repeats.
    auth = {"Authorization": "Bearer " + mint(
        key, "demo", "user-a", "profile:read profile:write")}
    with loopback(api) as port:
        if part == "edit":
            tag = exchange(port, "GET", BIO, auth)[0]["ETag"]
            edit = {**auth, "Content-Type": "application/json", "If-Match": tag}
            exchange(port, "PUT", BIO, edit, '{"bio":"Engineer"}')
            exchange(port, "PUT", BIO, edit, '{"bio":"Writer"}')
        elif part == "page":
            exchange(port, "GET", "/v1/users?limit=2")
        else:
            api.web_origin = WEB
            exchange(port, "OPTIONS", BIO, {
                "Origin": WEB, "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers":
                    "authorization,content-type,if-match"})


if __name__ == "__main__":
    for part in sys.argv[1:] or ("edit", "page", "preflight"):
        main(part)
