"""A small profile service for chapter 13. Local use only."""
# tag::provider[]
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from threading import Thread

PROFILES = {}


class Provider(BaseHTTPRequestHandler):
    def do_GET(self):
        profile = PROFILES.get(self.path.removeprefix("/v1/users/"))
        if profile is None:
            self.reply(404, {"title": "Profile not found"})
        else:
            self.reply(200, self.public(profile))

    def public(self, profile):
        return {name: profile[name]
                for name in ("id", "username", "bio")}

    def reply(self, status, value):
        body = json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
# end::provider[]

    # tag::edit[]
    def do_PUT(self):
        profile = PROFILES[self.path.split("/")[3]]
        length = int(self.headers["Content-Length"])
        value = json.loads(self.rfile.read(length))
        if set(value) != {"bio"} or not isinstance(value["bio"], str):
            self.reply(422, {"title": "Send one member, bio"})
        else:
            profile["bio"] = value["bio"]
            self.reply(200, self.public(profile))
    # end::edit[]

    def log_message(self, *args):
        pass


# tag::running[]
@contextmanager
def running(handler=Provider):
    server = HTTPServer(("127.0.0.1", 0), handler)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
# end::running[]
