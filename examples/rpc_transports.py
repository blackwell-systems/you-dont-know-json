"""Loopback demonstration adapters. NOT production HTTP or WS servers."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

from rpc_protocol import MAX_BYTES


# tag::handler[]
def http_handler(dispatcher):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(2)
        # end::handler[]

        # tag::finish[]
        def finish_response(self, status, body=b""):
            self.send_response(status)
            if body:
                self.send_header("Content-Type", "application/json")
            if status != 204:
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)
        # end::finish[]

        # tag::http[]
        def do_POST(self):
            if self.path != "/rpc":
                return self.finish_response(404)
            if self.headers.get_content_type() != "application/json":
                return self.finish_response(415)
            if self.headers.get("Transfer-Encoding"):
                return self.finish_response(400)
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not lengths[0].isascii():
                return self.finish_response(400)
            if not lengths[0].isdecimal() or len(lengths[0]) > 9:
                return self.finish_response(400)
            size = int(lengths[0])
            if size > MAX_BYTES:
                return self.finish_response(413)
            body = self.rfile.read(size)
            if len(body) != size:
                return self.finish_response(400)
            reply = dispatcher.handle(body)
            if reply is None:
                return self.finish_response(204)
            self.finish_response(200, reply)
        # end::http[]
    return Handler


@contextmanager
def http_server(dispatcher):
    server = ThreadingHTTPServer(("127.0.0.1", 0),
                                 http_handler(dispatcher))
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


# tag::websocket[]
def websocket_handler(dispatcher):
    def handle(connection):
        for message in connection:
            if not isinstance(message, str):
                connection.close(1003, "Text messages required")
                return
            reply = dispatcher.handle(message.encode("utf-8"))
            if reply is not None:
                connection.send(reply.decode("utf-8"))
    return handle
# end::websocket[]


@contextmanager
def websocket_server(dispatcher):
    from websockets.sync.server import serve
    with serve(websocket_handler(dispatcher), "127.0.0.1", 0,
               max_size=MAX_BYTES) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server.socket.getsockname()[1]
        finally:
            server.shutdown()
            thread.join()
