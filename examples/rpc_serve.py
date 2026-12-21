"""Serve chapter 6's dispatcher on this computer only."""
# tag::serve[]
from http.server import ThreadingHTTPServer

from rpc_protocol import SocialDev
from rpc_transports import http_handler

if __name__ == "__main__":
    dispatcher = SocialDev().dispatcher("user-a")
    server = ThreadingHTTPServer(("127.0.0.1", 8765),
                                 http_handler(dispatcher))
    server.serve_forever()
# end::serve[]
