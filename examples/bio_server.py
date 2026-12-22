"""Serve the biography resource of chapter 11 on this computer only."""
# tag::handler[]
import re
from http.server import BaseHTTPRequestHandler, HTTPServer

from api_negotiation import HeaderError
from api_server import API, problem
from api_state import ApiFault


class Handler(BaseHTTPRequestHandler):
    def route(self):
        match = re.fullmatch(r"/v1/users/(user-[a-z])/bio", self.path)
        if match is None:
            raise ApiFault(404, "not-found", "Resource not found.")
        if self.command == "GET":
            return self.server.api.read(self.headers, match[1], True)
        length = self.headers.get("Content-Length", "")
        if not length:
            raise ApiFault(411, "length", "Content length required.")
        if not re.fullmatch("[0-9]{1,4}", length) or int(length) > 2048:
            raise ApiFault(413, "size", "At most 2048 bytes.")
        return self.server.api.write(self.headers, match[1],
                                     self.command,
                                     self.rfile.read(int(length)))
    # end::handler[]

    # tag::answer[]
    def answer(self):
        try:
            status, fields, body = self.route()
        except ApiFault as fault:
            status, fields, body = problem(fault)
        except HeaderError:
            status, fields, body = problem(ApiFault(
                400, "request", "Unsupported request syntax."))
        self.send_response(status)
        for name, value in fields.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_PUT = do_PATCH = answer
    # end::answer[]

    def setup(self):
        super().setup()
        self.connection.settimeout(5)


# tag::start[]
def serve(port=8765):
    from cryptography.hazmat.primitives.asymmetric import rsa
    from security_tokens import Verifier, mint

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    server = HTTPServer(("127.0.0.1", port), Handler)
    server.api = API(Verifier({"demo": key.public_key()}))
    token = mint(key, "demo", "user-a", "profile:read profile:write")
    return server, token


if __name__ == "__main__":
    server, token = serve()
    print("TOKEN=" + token, flush=True)
    server.serve_forever()
# end::start[]
