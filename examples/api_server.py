"""Bounded loopback HTTP/1.0 teaching fixture, NOT a production gateway."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import secrets
import threading
import time
from urllib.parse import urlsplit, parse_qs

from api_negotiation import negotiated, HeaderError, JSON
from api_pages import keyset, read_cursor, next_link, CursorError
from api_state import Accounts, ApiFault, bio_tag, entity_tag, projected
from security_tokens import InvalidToken
from wire_formats import json_bytes

PATCH_TYPES = ("application/json-patch+json", "application/merge-patch+json")
TAG = r'"[0-9a-f]{64}"'
MAX_BODY = 2048


# tag::problem[]
def problem(fault):
    value = {"type": "https://errors.example.test/" + fault.code,
             "title": fault.code.replace("-", " ").capitalize(),
             "status": fault.status, "detail": fault.detail}
    if fault.errors is not None:
        value["errors"] = fault.errors
    headers = {"Content-Type": "application/problem+json",
               "Cache-Control": "no-store", **fault.headers}
    return fault.status, headers, json_bytes(value)
# end::problem[]


# tag::cors[]
def share(allowed, method, headers, fields):
    """Let browser code from one web origin use this API."""
    vary = fields.get("Vary")
    fields["Vary"] = f"{vary}, Origin" if vary else "Origin"
    if headers.get_all("Origin", []) != [allowed]:
        return
    fields["Access-Control-Allow-Origin"] = allowed
    fields["Access-Control-Expose-Headers"] = "ETag, Retry-After"
    if (method == "OPTIONS"
            and header(headers, "Access-Control-Request-Method")):
        fields["Access-Control-Allow-Methods"] = "GET, PUT, PATCH"
        fields["Access-Control-Allow-Headers"] = (
            "Authorization, Content-Type, If-Match")
        fields["Access-Control-Max-Age"] = "600"
# end::cors[]


def header(headers, name):
    values = headers.get_all(name, [])
    if len(values) > 1:
        raise ApiFault(400, "header-profile", "Repeated header field.")
    return values[0] if values else None


# tag::weak-match[]
def none_match(field, current):
    if field is None:
        return False
    if field.strip() == "*":
        return True
    tags = [part.strip() for part in field.split(",")]
    if any(not re.fullmatch(r"(?:W/)?" + TAG, tag) for tag in tags):
        raise HeaderError("outside validator profile")
    return any(tag.removeprefix("W/") == current for tag in tags)
# end::weak-match[]


# tag::require-match[]
def require_match(field):
    if field is None:
        raise ApiFault(428, "precondition-required",
                       "Supply biography ETag.")
    if not re.fullmatch(TAG, field):
        raise ApiFault(400, "validator-profile",
                       "One strong ETag required.")
    return field
# end::require-match[]


class API:
    def __init__(self, verifier, limiter=None, clock=time.monotonic,
                 web_origin=None):
        self.accounts = Accounts()
        self.verifier = verifier
        self.cursor_key = secrets.token_bytes(32)
        self.limiter = limiter
        self.clock = clock
        self.web_origin = web_origin

    # tag::authorize[]
    def authority(self, headers, user, scope):
        auth = header(headers, "Authorization") or ""
        try:
            scheme, token = auth.split(" ", 1)
            if scheme.lower() != "bearer":
                raise InvalidToken("wrong scheme")
            principal = self.verifier.verify(token)
        except (ValueError, InvalidToken):
            raise ApiFault(401, "unauthenticated",
                           "Credential required.",
                           {"WWW-Authenticate":
                            'Bearer realm="socialdev"'})
        if scope not in principal.scopes or principal.subject != user:
            raise ApiFault(403, "forbidden", "Operation not permitted.")
        return principal
    # end::authorize[]

    def variant(self, value, headers, bio=False):
        offer = {}
        if bio:
            offer = {"media": (JSON,), "codings": ("identity",)}
        selected = negotiated(value, header(headers, "Accept"),
                              header(headers, "Accept-Encoding"), **offer)
        if selected is None:
            raise ApiFault(406, "not-acceptable", "No supported variant.",
                           {"Vary": "Accept, Accept-Encoding"})
        return selected

    # tag::conditional-read[]
    def read(self, headers, user, bio):
        if bio:
            self.authority(headers, user, "profile:read")
        account = self.accounts.row(user)
        value = {"bio": account["bio"]} if bio else projected(account)
        out, body = self.variant(value, headers, bio)
        tag = bio_tag(account) if bio else entity_tag(
            out["Content-Type"],
            out.get("Content-Encoding", "identity"), body)
        out["ETag"] = tag
        out["Cache-Control"] = (
            "no-store" if bio else "public, max-age=0")
        if none_match(header(headers, "If-None-Match"), tag):
            out.pop("Content-Length")
            return 304, out, b""
        return 200, out, body
    # end::conditional-read[]

    def page(self, query, headers):
        if len(query) > 1024:
            raise ApiFault(400, "query", "Query too long.")
        try:
            args = parse_qs(query, strict_parsing=True,
                            keep_blank_values=True, max_num_fields=3)
            if any(len(v) != 1 for v in args.values()):
                raise ValueError()
            if set(args) - {"prefix", "limit", "cursor"}:
                raise ValueError()
            prefix = args.get("prefix", [""])[0]
            raw_limit = args.get("limit", ["2"])[0]
            if not re.fullmatch(r"[a-z]{0,20}", prefix):
                raise ValueError()
            if not re.fullmatch(r"[1-4]", raw_limit):
                raise ValueError()
            limit = int(raw_limit)
            token = args.get("cursor", [None])[0]
            after = None if token is None else read_cursor(
                self.cursor_key, token, prefix, limit)
        except (ValueError, CursorError):
            raise ApiFault(400, "query", "Invalid page query.") from None
        rows, next_key = keyset(self.accounts.records(), prefix, limit, after)
        link = next_link(self.cursor_key, prefix, limit, next_key)
        value = {"items": [projected(r) for r in rows], "next": link}
        out, body = self.variant(value, headers)
        out["Cache-Control"] = "no-store"
        if link:
            out["Link"] = f'<{link}>; rel="next"'
        return 200, out, body

    # tag::write[]
    def write(self, headers, user, method, raw):
        principal = self.authority(headers, user, "profile:write")
        media = (header(headers, "Content-Type") or "").lower()
        coding = header(headers, "Content-Encoding") or "identity"
        permitted = (JSON,) if method == "PUT" else PATCH_TYPES
        if media not in permitted or coding != "identity":
            raise ApiFault(415, "unsupported-media",
                           "Unsupported edit format.",
                           {"Accept-Patch": ", ".join(PATCH_TYPES)})
        expected = require_match(header(headers, "If-Match"))
        if self.limiter:
            delay = self.limiter.admit(principal.subject, self.clock())
            if delay:
                raise ApiFault(429, "quota", "Try again later.",
                               {"Retry-After": str(delay)})
        self.accounts.update(user, expected, media, raw)
        # No validator on this transformed write response. Re-read it.
        return 204, {"Cache-Control": "no-store"}, b""
    # end::write[]

    def dispatch(self, method, target, headers, body):
        try:
            url = urlsplit(target)
        except ValueError:
            raise ApiFault(400, "target", "Invalid target.") from None
        if url.scheme or url.netloc or url.fragment:
            raise ApiFault(400, "target", "Origin-form target required.")
        collection = url.path == "/v1/users"
        match = re.fullmatch(r"/v1/users/(user-[a-z])(/bio)?", url.path)
        if not collection and not match:
            raise ApiFault(404, "not-found", "Resource not found.")
        bio = bool(match and match[2])
        allow = "GET, HEAD, OPTIONS" + (", PUT, PATCH" if bio else "")
        if method not in allow.split(", "):
            raise ApiFault(405, "method", "Method not supported.",
                           {"Allow": allow})
        if (not collection and url.query
                or method not in ("PUT", "PATCH") and body):
            raise ApiFault(400, "request", "Unexpected query or body.")
        # Selected conditional forms only. Fail rather than ignore others.
        for name in ("If-Modified-Since", "If-Unmodified-Since", "If-Range",
                     "Range"):
            if header(headers, name) is not None:
                raise ApiFault(400, "header-profile",
                               "Unsupported conditional or range field.")
        if method not in ("PUT", "PATCH") and header(headers, "If-Match") is not None:
            raise ApiFault(400, "header-profile", "Use the edit resource.")
        if (collection or method not in ("GET", "HEAD")) and header(
                headers, "If-None-Match") is not None:
            raise ApiFault(400, "header-profile", "Conditional read only.")
        if method == "OPTIONS":
            out = {"Allow": allow}
            if bio:
                out["Accept-Patch"] = ", ".join(PATCH_TYPES)
            return 204, out, b""
        if method in ("GET", "HEAD"):
            return self.page(url.query, headers) if collection else self.read(
                headers, match[1], bio)
        return self.write(headers, match[1], method, body)


def handler_for(api):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def log_message(self, *_args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(2)

        def body(self):
            if self.headers.get_all("Transfer-Encoding"):
                raise ApiFault(400, "framing", "Transfer coding not admitted.")
            length = header(self.headers, "Content-Length")
            if length is None:
                if self.command in ("PUT", "PATCH"):
                    raise ApiFault(411, "length", "Content length required.")
                return b""
            if not re.fullmatch(r"[0-9]{1,9}", length):
                raise ApiFault(400, "framing", "Invalid content length.")
            size = int(length)
            if size > MAX_BODY:
                raise ApiFault(413, "size", "Request body too large.")
            data = self.rfile.read(size)
            if len(data) != size:
                raise ApiFault(400, "framing", "Incomplete request body.")
            return data

        def serve(self):
            self.close_connection = True
            # tag::faults[]
            try:
                status, fields, body = api.dispatch(
                    self.command, self.path, self.headers, self.body())
            except ApiFault as fault:
                status, fields, body = problem(fault)
            except HeaderError:
                status, fields, body = problem(
                    ApiFault(400, "request",
                             "Unsupported request syntax."))
            except TimeoutError:
                status, fields, body = problem(
                    ApiFault(408, "timeout", "Request body timed out."))
            # end::faults[]
            if api.web_origin:
                share(api.web_origin, self.command, self.headers, fields)
            self.send_response(status)
            for name, value in fields.items():
                self.send_header(name, value)
            if status not in (204, 304) and "Content-Length" not in fields:
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD" and status not in (204, 304):
                self.wfile.write(body)

        do_GET = do_HEAD = do_OPTIONS = do_PUT = do_PATCH = serve
        do_POST = do_DELETE = serve

    return Handler


@contextmanager
def loopback(api):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(api))
    thread = threading.Thread(target=server.serve_forever,
                              kwargs={"poll_interval": 0.01})
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
